"""Pipeline runs, evidence, policy decisions, deploys with an approval gate, reconciliation and audit.

Refusals that leave no side effect raise DomainError (rolled back). Refusals and outcomes that must still be
audited (a blocked deploy, an unknown remote outcome) are returned as responses, so their audit rows commit.
"""

import hashlib
import json
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from . import telemetry
from .config import Settings
from .context import current_purpose, current_request_id
from .contracts import (
    AuditEvent,
    DecisionView,
    DeployView,
    DomainError,
    EvidenceIn,
    EvidenceView,
    RunCreate,
    RunView,
    SeedResult,
)
from .db import AuditEventRow, GateEvidenceRow, IdempotencyRow, PipelineRunRow, utcnow
from .deploy.target import FixtureDeployTarget, TransientReadError
from .gates.base import EvidenceRecord, RunContext
from .gates.engine import evaluate_profile
from .policy.catalog import Policy
from .resilience import UnknownRemoteOutcome, read_with_retries, write_once

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
CREATE_ROLES = {"author", "operator"}
EVIDENCE_ROLES = {"author", "operator"}
APPROVAL_ROLES = {"reviewer", "operator"}
DEPLOY_ROLES = {"operator"}


def _body_hash(payload: Any) -> str:
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode()).hexdigest()


def _error_body(code: str, message: str, details: dict | None = None) -> dict:
    return {"error": {"code": code, "message": message, "details": details}, "request_id": current_request_id()}


def _record(row: GateEvidenceRow) -> EvidenceRecord:
    return EvidenceRecord(
        gate_id=row.gate_id, tool=row.tool, status=row.status, commit_sha=row.commit_sha,
        image_digest=row.image_digest, evidence_ref=row.evidence_ref, metrics=dict(row.metrics or {}),
        actor=row.actor, actor_role=row.actor_role,
    )


def _evidence_view(row: GateEvidenceRow) -> EvidenceView:
    return EvidenceView(
        gate_id=row.gate_id, tool=row.tool, status=row.status, commit_sha=row.commit_sha,
        image_digest=row.image_digest, evidence_ref=row.evidence_ref, metrics=dict(row.metrics or {}),
        actor=row.actor, actor_role=row.actor_role, recorded_at=row.recorded_at,
    )


def _run_view(run: PipelineRunRow, evidence: list[GateEvidenceRow]) -> RunView:
    return RunView(
        run_id=run.run_id, repo=run.repo, branch=run.branch, commit_sha=run.commit_sha,
        image_digest=run.image_digest, submitted_by=run.submitted_by, deploy_status=run.deploy_status,
        deployed_at=run.deployed_at, created_at=run.created_at,
        evidence=[_evidence_view(row) for row in sorted(evidence, key=lambda r: r.gate_id)],
    )


class PipelineService:
    def __init__(self, sessionmaker: async_sessionmaker, target: FixtureDeployTarget, settings: Settings, policy: Policy):
        self.sm = sessionmaker
        self.target = target
        self.settings = settings
        self.policy = policy

    # ------------------------------------------------------------ helpers

    @staticmethod
    def _require(principal, roles: set[str]) -> None:
        if principal.role not in roles:
            raise DomainError(403, "forbidden", f"role {principal.role!r} may not perform this action")

    @staticmethod
    def _audit(session, principal, run_id: str | None, action: str, outcome: str, detail: dict) -> None:
        session.add(AuditEventRow(
            tenant_id=principal.tenant_id, run_id=run_id, action=action, outcome=outcome,
            actor=principal.caller_id, role=principal.role, detail=detail,
            request_id=current_request_id(), purpose=current_purpose(), created_at=utcnow(),
        ))

    async def _idempotent(self, principal, key: str | None, operation: str, payload: Any, work) -> tuple[int, dict]:
        """Run work() in one transaction. With a key, a repeat of the same request replays the stored response."""
        request_hash = _body_hash({"operation": operation, "body": payload})
        async with self.sm() as session, session.begin():
            if key:
                stored = await session.get(IdempotencyRow, (principal.tenant_id, key))
                if stored is not None:
                    if stored.request_hash != request_hash or stored.operation != operation:
                        raise DomainError(409, "idempotency_conflict", "This Idempotency-Key was used for a different request")
                    telemetry.idempotent_replays.inc()
                    return stored.status_code, stored.response
            status, body = await work(session)
            if key:
                session.add(IdempotencyRow(
                    tenant_id=principal.tenant_id, key=key, operation=operation, request_hash=request_hash,
                    status_code=status, response=body, created_at=utcnow(),
                ))
            return status, body

    async def _load_run(self, session, principal, run_id: str, lock: bool = False) -> PipelineRunRow:
        stmt = select(PipelineRunRow).where(PipelineRunRow.tenant_id == principal.tenant_id, PipelineRunRow.run_id == run_id)
        if lock:
            stmt = stmt.with_for_update()
        run = (await session.execute(stmt)).scalar_one_or_none()
        if run is None:
            raise DomainError(404, "not_found", "No such pipeline run in this tenant")
        return run

    async def _evidence(self, session, principal, run_id: str) -> list[GateEvidenceRow]:
        stmt = select(GateEvidenceRow).where(GateEvidenceRow.tenant_id == principal.tenant_id, GateEvidenceRow.run_id == run_id)
        return list((await session.execute(stmt)).scalars())

    def _decide(self, run: PipelineRunRow, rows: list[GateEvidenceRow], profile: str) -> DecisionView:
        ctx = RunContext(run.run_id, run.commit_sha, run.image_digest, run.submitted_by)
        evidence = {row.gate_id: _record(row) for row in rows}
        with telemetry.tracer.start_as_current_span("policy.evaluate") as span:
            span.set_attribute("policy.profile", profile)
            span.set_attribute("policy.gates", len(evidence))
            result = evaluate_profile(self.policy, profile, ctx, evidence)
            span.set_attribute("policy.decision", result["decision"])
        for gate in result["results"]:
            telemetry.gate_results.labels(gate=gate["gate_id"], status=gate["status"]).inc()
        telemetry.policy_decisions.labels(profile=profile, decision=result["decision"]).inc()
        return DecisionView(run_id=run.run_id, **result)

    # ------------------------------------------------------------ runs

    async def create_run(self, principal, body: RunCreate, key: str | None) -> tuple[int, dict]:
        self._require(principal, CREATE_ROLES)

        async def work(session):
            run_id = str(uuid.uuid4())
            run = PipelineRunRow(
                tenant_id=principal.tenant_id, run_id=run_id, repo=body.repo, branch=body.branch,
                commit_sha=body.commit_sha, image_digest=body.image_digest, submitted_by=principal.caller_id,
                deploy_status="none", created_at=utcnow(),
            )
            session.add(run)
            await session.flush()
            self._audit(session, principal, run_id, "create_run", "applied", {"branch": body.branch})
            return 201, _run_view(run, []).model_dump(mode="json")

        return await self._idempotent(principal, key, "create_run", body.model_dump(mode="json"), work)

    async def list_runs(self, principal) -> list[RunView]:
        async with self.sm() as session:
            stmt = (select(PipelineRunRow).where(PipelineRunRow.tenant_id == principal.tenant_id)
                    .order_by(PipelineRunRow.created_at.desc()).limit(100))
            runs = list((await session.execute(stmt)).scalars())
            out = []
            for run in runs:
                out.append(_run_view(run, await self._evidence(session, principal, run.run_id)))
            return out

    async def get_run(self, principal, run_id: str) -> RunView:
        async with self.sm() as session:
            run = await self._load_run(session, principal, run_id)
            return _run_view(run, await self._evidence(session, principal, run_id))

    async def add_evidence(self, principal, run_id: str, gate_id: str, body: EvidenceIn, key: str | None) -> tuple[int, dict]:
        if gate_id not in self.policy.gates:
            raise DomainError(404, "not_found", "That gate is not in the policy")
        self._require(principal, APPROVAL_ROLES if gate_id == "approval" else EVIDENCE_ROLES)
        payload = {"run_id": run_id, "gate_id": gate_id, **body.model_dump(mode="json")}

        async def work(session):
            await self._load_run(session, principal, run_id, lock=True)
            stmt = select(GateEvidenceRow).where(
                GateEvidenceRow.tenant_id == principal.tenant_id, GateEvidenceRow.run_id == run_id,
                GateEvidenceRow.gate_id == gate_id,
            )
            existing = (await session.execute(stmt)).scalar_one_or_none()
            if existing is not None:
                same = (existing.tool, existing.status, existing.commit_sha, existing.image_digest,
                        existing.evidence_ref, dict(existing.metrics or {})) == (
                    body.tool, body.status, body.commit_sha, body.image_digest, body.evidence_ref, body.metrics)
                if same and existing.actor == principal.caller_id:
                    return 200, _evidence_view(existing).model_dump(mode="json")
                raise DomainError(409, "evidence_exists", f"Evidence for {gate_id} is already recorded for this run")
            row = GateEvidenceRow(
                tenant_id=principal.tenant_id, run_id=run_id, gate_id=gate_id, tool=body.tool, status=body.status,
                commit_sha=body.commit_sha, image_digest=body.image_digest, evidence_ref=body.evidence_ref,
                metrics=body.metrics, actor=principal.caller_id, actor_role=principal.role, recorded_at=utcnow(),
            )
            session.add(row)
            self._audit(session, principal, run_id, "record_evidence", "applied", {"gate": gate_id, "status": body.status})
            await session.flush()
            return 201, _evidence_view(row).model_dump(mode="json")

        return await self._idempotent(principal, key, f"evidence:{gate_id}", payload, work)

    async def evaluate(self, principal, run_id: str, profile: str) -> DecisionView:
        if profile not in self.policy.profiles:
            raise DomainError(422, "validation_error", "Unknown profile", {"profiles": list(self.policy.profiles)})
        async with self.sm() as session, session.begin():
            run = await self._load_run(session, principal, run_id)
            decision = self._decide(run, await self._evidence(session, principal, run_id), profile)
            self._audit(session, principal, run_id, "evaluate", decision.decision,
                        {"profile": profile, "blocking": decision.blocking_gates})
            return decision

    # ------------------------------------------------------------ deploy and reconcile

    async def deploy(self, principal, run_id: str, key: str | None) -> tuple[int, dict]:
        self._require(principal, DEPLOY_ROLES)

        async def work(session):
            run = await self._load_run(session, principal, run_id, lock=True)
            if run.deploy_status == "deployed":
                raise DomainError(409, "already_deployed", "This run is already deployed")
            if run.deploy_status == "unknown":
                raise DomainError(409, "deploy_outcome_unknown", "A previous deploy has an unknown outcome; reconcile it first")
            rows = await self._evidence(session, principal, run_id)
            decision = self._decide(run, rows, "deploy")
            if decision.decision == "block":
                self._audit(session, principal, run_id, "deploy", "refused", {"blocking": decision.blocking_gates})
                telemetry.deploy_attempts.labels(outcome="refused").inc()
                body = _error_body("gate_failed", "A required gate did not pass, so the deploy was refused",
                                   {"decision": decision.model_dump(mode="json")})
                return 422, body
            digest = next(r.image_digest for r in rows if r.gate_id == "container_build")
            deadline = self.settings.deploy_deadline_ms / 1000
            try:
                with telemetry.tracer.start_as_current_span("deploy.write"):
                    await write_once(lambda: self.target.deploy(principal.tenant_id, run_id, digest), deadline_s=deadline)
            except UnknownRemoteOutcome:
                run.deploy_status = "unknown"
                self._audit(session, principal, run_id, "deploy", "unknown_outcome", {"digest": digest})
                telemetry.deploy_attempts.labels(outcome="unknown").inc()
                telemetry.unknown_outcomes.labels(operation="deploy").inc()
                body = _error_body("unknown_remote_outcome",
                                   "The deploy acknowledgement was lost. Reconcile this run before retrying.",
                                   {"run_id": run_id})
                return 502, body
            run.deploy_status = "deployed"
            run.deployed_at = utcnow()
            self._audit(session, principal, run_id, "deploy", "applied", {"digest": digest})
            telemetry.deploy_attempts.labels(outcome="applied").inc()
            view = DeployView(run_id=run_id, deploy_status="deployed", decision=decision)
            return 200, view.model_dump(mode="json")

        return await self._idempotent(principal, key, "deploy", {"run_id": run_id}, work)

    async def reconcile(self, principal, run_id: str) -> RunView:
        self._require(principal, DEPLOY_ROLES)
        async with self.sm() as session, session.begin():
            run = await self._load_run(session, principal, run_id, lock=True)
            if run.deploy_status == "unknown":
                deadline = self.settings.deploy_deadline_ms / 1000
                try:
                    landed, attempts = await read_with_retries(
                        lambda: self.target.has(principal.tenant_id, run_id), deadline_s=deadline,
                        retries=self.settings.read_retries, transient=(TransientReadError,),
                        on_retry=telemetry.read_retries.inc,
                    )
                except Exception as exc:
                    raise DomainError(503, "dependency_unavailable", "The deploy target could not be read") from exc
                run.deploy_status = "deployed" if landed else "none"
                if landed:
                    run.deployed_at = utcnow()
                self._audit(session, principal, run_id, "reconcile", "resolved",
                            {"landed": landed, "attempts": attempts})
            rows = await self._evidence(session, principal, run_id)
            return _run_view(run, rows)

    # ------------------------------------------------------------ audit, policy, fixtures

    async def audit(self, principal, run_id: str | None, limit: int) -> list[AuditEvent]:
        async with self.sm() as session:
            stmt = select(AuditEventRow).where(AuditEventRow.tenant_id == principal.tenant_id)
            if run_id:
                stmt = stmt.where(AuditEventRow.run_id == run_id)
            stmt = stmt.order_by(AuditEventRow.id.desc()).limit(limit)
            rows = list((await session.execute(stmt)).scalars())
            return [AuditEvent(id=r.id, run_id=r.run_id, action=r.action, outcome=r.outcome, actor=r.actor,
                               role=r.role, detail=r.detail or {}, request_id=r.request_id, purpose=r.purpose,
                               created_at=r.created_at) for r in rows]

    async def seed(self, principal) -> SeedResult:
        self._require(principal, DEPLOY_ROLES)
        scenarios = json.loads((FIXTURES / "runs.json").read_text(encoding="utf-8"))["scenarios"]
        created: list[str] = []
        async with self.sm() as session, session.begin():
            for scenario in scenarios:
                run_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"p46/{principal.tenant_id}/{scenario['id']}"))
                if await session.get(PipelineRunRow, (principal.tenant_id, run_id)) is not None:
                    continue
                spec = scenario["run"]
                session.add(PipelineRunRow(
                    tenant_id=principal.tenant_id, run_id=run_id, repo=spec["repo"], branch=spec["branch"],
                    commit_sha=spec["commit_sha"], image_digest=spec.get("image_digest"),
                    submitted_by=spec["submitted_by"], deploy_status="none", created_at=utcnow(),
                ))
                for gate_id, item in scenario["evidence"].items():
                    actor = item.pop("actor")
                    actor_role = item.pop("actor_role")
                    checked = EvidenceIn(**item)  # fixtures must satisfy the same contract as the API
                    session.add(GateEvidenceRow(
                        tenant_id=principal.tenant_id, run_id=run_id, gate_id=gate_id, tool=checked.tool,
                        status=checked.status, commit_sha=checked.commit_sha, image_digest=checked.image_digest,
                        evidence_ref=checked.evidence_ref, metrics=checked.metrics, actor=actor,
                        actor_role=actor_role, recorded_at=utcnow(),
                    ))
                self._audit(session, principal, run_id, "seed_run", "applied", {"scenario": scenario["id"]})
                created.append(run_id)
        return SeedResult(created_runs=created, skipped=not created)

    def scenarios(self) -> list[dict]:
        return json.loads((FIXTURES / "runs.json").read_text(encoding="utf-8"))["scenarios"]

    @staticmethod
    def now() -> datetime:
        return datetime.now(UTC)
