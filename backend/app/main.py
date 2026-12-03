"""FastAPI application: pipeline runs, evidence, policy decisions, approval-gated deploys, audit and operations.

Every request carries X-API-Key. The tenant and role come from the key, never from the body. Writes that can
have side effects accept an Idempotency-Key. Gate logic lives in app/gates, not here.
"""

import hmac
import re
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Any

from fastapi import Body, Depends, FastAPI, Header, Query, Request, Response
from fastapi import Path as ApiPath
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from sqlalchemy import text
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import telemetry
from .config import CONTRACT_VERSION, SERVICE_NAME, SERVICE_VERSION, Settings
from .context import current_request_id, set_purpose, set_request_id
from .contracts import (
    AuditEvent,
    DecisionView,
    DomainError,
    ErrorResponse,
    EvidenceIn,
    EvidenceView,
    HealthStatus,
    MeView,
    Principal,
    RunCreate,
    RunView,
    SeedResult,
)
from .db import create_schema, make_engine, make_sessionmaker
from .deploy.target import FixtureDeployTarget
from .policy.catalog import current_policy
from .service import PipelineService

DESCRIPTION = """
A secure CI/CD gate for agent releases. A pipeline run carries evidence from each gate (lint, tests, SAST,
dependency audit, secret scan, container build, SBOM, signature, human approval). The policy engine decides
allow or block. Only an operator can deploy, and only when every required gate of the deploy profile passes.

**Correlation:** `X-Request-ID` is echoed back on every response. An optional `X-Request-Purpose` is stored with
each audit event.

**Authenticate** with `X-API-Key`. The key maps to a tenant, a caller and one role: `reader` (read and evaluate),
`author` (create runs, record automated evidence), `reviewer` (record approvals), `operator` (deploy, reconcile).

**Decisions:** a missing required gate, a failed gate, or evidence bound to another commit blocks the run.
A blocked deploy returns `422 gate_failed` and is audited. A lost deploy acknowledgement returns
`502 unknown_remote_outcome`; reconcile the run before retrying.
"""

TAGS = [
    {"name": "Operations", "description": "Liveness, readiness and metrics."},
    {"name": "Identity", "description": "Who the key belongs to and what the role may do."},
    {"name": "Policy", "description": "The versioned gate policy: gates, profiles and thresholds."},
    {"name": "Pipeline runs", "description": "Runs, recorded evidence and policy decisions."},
    {"name": "Release", "description": "Approval-gated deploys and reconciliation of unknown outcomes."},
    {"name": "Audit", "description": "Append-only record of every attempt."},
    {"name": "Fixtures", "description": "Fixture-mode scenario runs for demos and tests."},
    {"name": "Knowledge", "description": "Allowlisted source excerpts for the Knowledge Base."},
]

CODE_MODULES = {
    "policy": "policy/required_gates.json",
    "policy_catalog": "policy/catalog.py",
    "engine": "gates/engine.py",
    "gate_base": "gates/base.py",
    "gate_registry": "gates/checks/__init__.py",
    "gate_lint": "gates/checks/lint.py",
    "gate_sast": "gates/checks/sast.py",
    "gate_signature": "gates/checks/signature.py",
    "gate_approval": "gates/checks/approval.py",
    "contracts": "contracts.py",
    "service": "service.py",
    "resilience": "resilience.py",
    "deploy_target": "deploy/target.py",
    "db": "db.py",
    "main": "main.py",
}

PURPOSE_PATTERN = re.compile(r"[^A-Za-z0-9 ._:/-]")
ROLE_ACTIONS = {
    "reader": ["read runs", "read policy", "evaluate a run", "read audit"],
    "author": ["create runs", "record automated evidence"],
    "reviewer": ["record approval"],
    "operator": ["deploy an approved run", "reconcile a deploy", "seed fixtures"],
}

RunParam = Annotated[str, ApiPath(description="Pipeline run id (UUID)", examples=["7f1c2e4a-3b5d-4c6e-8f90-1a2b3c4d5e6f"])]
GateParam = Annotated[str, ApiPath(description="A gate id from the policy", examples=["sast"])]
IdemKey = Annotated[str | None, Header(alias="Idempotency-Key", min_length=8, max_length=128,
                                       description="Repeat with the same key and body to replay the stored result.")]
ProfileQuery = Annotated[str, Query(description="Policy profile to evaluate", examples=["deploy"])]

RUN_EXAMPLE = {
    "repo": "acme/agent-platform", "branch": "main",
    "commit_sha": "4f1c2a9b8e7d6c5b4a392817f0e1d2c3b4a59687",
    "image_digest": "sha256:" + "a" * 64,
}
EVIDENCE_EXAMPLE = {
    "tool": "bandit", "status": "passed", "commit_sha": "4f1c2a9b8e7d6c5b4a392817f0e1d2c3b4a59687",
    "image_digest": None, "evidence_ref": "artifacts/sast/bandit-report.json",
    "metrics": {"high": 0, "medium": 2, "low": 5},
}

ERROR_DOCS = {
    401: {"model": ErrorResponse, "description": "Missing or unknown X-API-Key"},
    403: {"model": ErrorResponse, "description": "The role may not perform this action"},
    404: {"model": ErrorResponse, "description": "No such run, gate or module in this tenant"},
    409: {"model": ErrorResponse, "description": "Conflicting evidence, already deployed, unknown outcome, or idempotency key reuse"},
    422: {"model": ErrorResponse, "description": "Validation failed, or a required gate did not pass (gate_failed)"},
    502: {"model": ErrorResponse, "description": "Unknown remote outcome from the deploy target; reconcile, then retry"},
    503: {"model": ErrorResponse, "description": "The deploy target could not be read during reconciliation"},
}


def _error(status: int, code: str, message: str, details: dict | None = None) -> JSONResponse:
    return JSONResponse(status_code=status, content={
        "error": {"code": code, "message": message, "details": details}, "request_id": current_request_id(),
    })


def create_app(settings: Settings | None = None, target: FixtureDeployTarget | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    telemetry.configure_tracing()
    engine = make_engine(settings.database_url)
    sessionmaker = make_sessionmaker(engine)
    policy = current_policy()
    target = target or FixtureDeployTarget(settings.deploy_mode)
    service = PipelineService(sessionmaker, target, settings, policy)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        await create_schema(engine)
        yield
        await engine.dispose()

    app = FastAPI(
        title="P46 Secure CI/CD Pipeline Gate",
        version=SERVICE_VERSION,
        description=DESCRIPTION,
        openapi_tags=TAGS,
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.service = service
    app.state.target = target

    async def caller(
        request: Request,
        x_api_key: Annotated[str | None, Header(alias="X-API-Key", description="Your API key. Never sent in the body.")] = None,
    ) -> Principal:
        if x_api_key:
            for known, principal in request.app.state.settings.auth_keys.items():
                if hmac.compare_digest(known.encode(), x_api_key.encode()):
                    return principal
        raise DomainError(401, "authentication_required", "Provide a valid X-API-Key")

    Caller = Annotated[Principal, Depends(caller)]

    @app.middleware("http")
    async def request_context(request: Request, call_next):
        incoming = request.headers.get("X-Request-ID", "")
        request_id = incoming[:64] if incoming else str(uuid.uuid4())
        set_request_id(request_id)
        set_purpose(PURPOSE_PATTERN.sub("", request.headers.get("X-Request-Purpose", ""))[:120])
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        route = request.scope.get("route")
        telemetry.http_requests.labels(route=getattr(route, "path", "other"), status=str(response.status_code)).inc()
        return response

    @app.exception_handler(DomainError)
    async def domain_error(_request: Request, exc: DomainError):
        return _error(exc.status, exc.code, exc.message, exc.details)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_request: Request, exc: RequestValidationError):
        return _error(422, "validation_error", "The request did not match the contract",
                      {"errors": jsonable_encoder(exc.errors())})

    @app.exception_handler(StarletteHTTPException)
    async def http_error(_request: Request, exc: StarletteHTTPException):
        code = "not_found" if exc.status_code == 404 else "http_error"
        return _error(exc.status_code, code, str(exc.detail))

    # ---------------------------------------------------------------- operations

    @app.get("/health/live", response_model=HealthStatus, tags=["Operations"], summary="Liveness",
             description="The process answers. Does not touch the database.")
    async def live() -> HealthStatus:
        return HealthStatus(status="ok", service=SERVICE_NAME, version=SERVICE_VERSION)

    @app.get("/health/ready", response_model=HealthStatus, tags=["Operations"], summary="Readiness",
             description="Answers 200 when the database accepts a query, otherwise 503.",
             responses={503: {"model": HealthStatus}})
    async def ready():
        try:
            async with sessionmaker() as session:
                await session.execute(text("SELECT 1"))
        except Exception:
            body = HealthStatus(status="unavailable", service=SERVICE_NAME, version=SERVICE_VERSION, database="unreachable")
            return JSONResponse(status_code=503, content=body.model_dump())
        return HealthStatus(status="ok", service=SERVICE_NAME, version=SERVICE_VERSION, database="ok")

    @app.get("/metrics", tags=["Operations"], summary="Prometheus metrics",
             description="Gate results, policy decisions, deploy outcomes, unknown outcomes and retries. Requires a key.")
    async def metrics(_: Caller) -> Response:
        return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)

    # ---------------------------------------------------------------- identity and policy

    @app.get("/api/v1/me", response_model=MeView, tags=["Identity"], summary="The caller behind the key")
    async def me(principal: Caller) -> MeView:
        return MeView(tenant_id=principal.tenant_id, caller_id=principal.caller_id, role=principal.role,
                      may=ROLE_ACTIONS.get(principal.role, []))

    @app.get("/api/v1/policy", tags=["Policy"], summary="The versioned gate policy",
             description="Gate order, profiles and thresholds. The file in the image is the only source of these values.")
    async def get_policy(_: Caller) -> dict[str, Any]:
        return {
            "policy_version": policy.version,
            "contract_version": CONTRACT_VERSION,
            "required_signer_workflow": policy.signer_workflow,
            "gates": [{"id": g.id, "title": g.title, "stage": g.stage} for g in policy.gates.values()],
            "profiles": [{"name": name, "title": title, "gates": gates} for name, (title, gates) in policy.profiles.items()],
            "thresholds": policy.thresholds,
        }

    # ---------------------------------------------------------------- pipeline runs

    @app.post("/api/v1/pipeline/runs", status_code=201, response_model=RunView, tags=["Pipeline runs"],
              summary="Create a pipeline run for one commit",
              description="Records the repository, branch and commit. Author or operator role. Idempotent with Idempotency-Key.",
              responses={403: ERROR_DOCS[403], 409: ERROR_DOCS[409], 422: ERROR_DOCS[422]})
    async def create_run(
        principal: Caller,
        body: Annotated[RunCreate, Body(openapi_examples={"main": {"summary": "A run on main", "value": RUN_EXAMPLE}})],
        idempotency_key: IdemKey = None,
    ) -> JSONResponse:
        status, content = await service.create_run(principal, body, idempotency_key)
        return JSONResponse(status_code=status, content=content)

    @app.get("/api/v1/pipeline/runs", response_model=list[RunView], tags=["Pipeline runs"],
             summary="List runs in this tenant", description="Newest first, with each run's evidence.")
    async def list_runs(principal: Caller) -> list[RunView]:
        return await service.list_runs(principal)

    @app.get("/api/v1/pipeline/runs/{run_id}", response_model=RunView, tags=["Pipeline runs"],
             summary="One run with its recorded evidence", responses={404: ERROR_DOCS[404]})
    async def get_run(run_id: RunParam, principal: Caller) -> RunView:
        return await service.get_run(principal, run_id)

    @app.post("/api/v1/pipeline/runs/{run_id}/evidence/{gate_id}", response_model=EvidenceView, status_code=201,
              tags=["Pipeline runs"], summary="Record the evidence for one gate",
              description="Author or operator role. The approval gate needs reviewer or operator. The actor is the key's caller; any approver named in the body is ignored. A second, different record for the same gate is refused.",
              responses=ERROR_DOCS)
    async def add_evidence(
        run_id: RunParam,
        gate_id: GateParam,
        body: Annotated[EvidenceIn, Body(openapi_examples={"sast": {"summary": "Bandit report with no high findings", "value": EVIDENCE_EXAMPLE}})],
        principal: Caller,
        idempotency_key: IdemKey = None,
    ) -> JSONResponse:
        status, content = await service.add_evidence(principal, run_id, gate_id, body, idempotency_key)
        return JSONResponse(status_code=status, content=content)

    @app.post("/api/v1/pipeline/runs/{run_id}/evaluate", response_model=DecisionView, tags=["Pipeline runs"],
              summary="Evaluate a run against one policy profile",
              description="Any role. Returns allow or block, every gate result and its reason. The decision is audited.",
              responses={404: ERROR_DOCS[404], 422: ERROR_DOCS[422]})
    async def evaluate(run_id: RunParam, principal: Caller, profile: ProfileQuery = "deploy") -> DecisionView:
        return await service.evaluate(principal, run_id, profile)

    # ---------------------------------------------------------------- release

    @app.post("/api/v1/pipeline/runs/{run_id}/deploy", tags=["Release"], summary="Deploy a run that passed every deploy gate",
              description="Operator role. Evaluates the deploy profile first. A block returns 422 gate_failed with no side effect. A lost acknowledgement returns 502 and marks the run unknown; it is not retried.",
              responses=ERROR_DOCS)
    async def deploy(run_id: RunParam, principal: Caller, idempotency_key: IdemKey = None) -> JSONResponse:
        status, content = await service.deploy(principal, run_id, idempotency_key)
        return JSONResponse(status_code=status, content=content)

    @app.post("/api/v1/pipeline/runs/{run_id}/reconcile", response_model=RunView, tags=["Release"],
              summary="Resolve an unknown deploy outcome by reading the target",
              description="Operator role. Reads the target with bounded retries. Changes state only for a run marked unknown.",
              responses={404: ERROR_DOCS[404], 503: ERROR_DOCS[503]})
    async def reconcile(run_id: RunParam, principal: Caller) -> RunView:
        return await service.reconcile(principal, run_id)

    # ---------------------------------------------------------------- audit

    @app.get("/api/v1/audit/events", response_model=list[AuditEvent], tags=["Audit"],
             summary="Recent attempts, newest first",
             description="Applied, refused, unknown-outcome and resolved events, each with actor, role, outcome and request ID.")
    async def audit_events(
        principal: Caller,
        run_id: Annotated[str | None, Query(description="Only events for this run")] = None,
        limit: Annotated[int, Query(ge=1, le=200)] = 50,
    ) -> list[AuditEvent]:
        return await service.audit(principal, run_id, limit)

    # ---------------------------------------------------------------- fixtures and knowledge

    def _fixture_mode_only() -> None:
        if not settings.fixture_mode:
            raise DomainError(404, "not_found", "Fixture helpers are disabled in this environment")

    @app.get("/api/v1/fixtures/scenarios", tags=["Fixtures"],
             summary="Scenario runs and their expected decisions",
             description="Each scenario names the decision the policy must reach for each profile.")
    async def scenarios(_: Caller) -> dict[str, Any]:
        _fixture_mode_only()
        return {"scenarios": [{k: v for k, v in s.items() if k != "evidence"} for s in service.scenarios()]}

    @app.post("/api/v1/fixtures/seed", response_model=SeedResult, tags=["Fixtures"],
              summary="Load the scenario runs", description="Operator role. Idempotent: existing scenario runs are skipped.",
              responses={403: ERROR_DOCS[403]})
    async def seed(principal: Caller) -> SeedResult:
        _fixture_mode_only()
        return await service.seed(principal)

    @app.get("/api/v1/code/{module}", tags=["Knowledge"], summary="Allowlisted source excerpt",
             responses={404: ERROR_DOCS[404]})
    def code(module: Annotated[str, ApiPath(description="A key from the allowlist")], principal: Caller) -> dict[str, str]:
        if module not in CODE_MODULES:
            raise DomainError(404, "not_found", "That module is not on the Knowledge Base allowlist")
        path = Path(__file__).resolve().parent / CODE_MODULES[module]
        return {"module": f"app/{CODE_MODULES[module]}", "source": path.read_text(encoding="utf-8")}

    return app


app = create_app()
