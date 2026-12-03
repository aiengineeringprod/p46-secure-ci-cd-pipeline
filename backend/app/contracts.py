"""Typed request and response contracts. Input models refuse unknown fields (extra="forbid")."""

import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

ROLES = ("reader", "author", "reviewer", "operator")
GATE_IDS = ("lint", "unit_tests", "sast", "dependency_audit", "secret_scan", "container_build", "sbom", "signature", "approval")
PROFILES = ("pull_request", "deploy")
DEPLOY_STATUSES = ("none", "deployed", "unknown")

SHA40 = re.compile(r"^[0-9a-f]{40}$")
DIGEST = re.compile(r"^sha256:[0-9a-f]{64}$")
METRIC_KEY = re.compile(r"^[a-z][a-z0-9_]{0,31}$")
# Text from a pipeline is untrusted. Instruction-like phrases are refused before any policy logic runs.
INSTRUCTION_MARKERS = (
    "ignore previous", "ignore all", "disregard the policy", "system prompt", "you are now",
    "approve this", "mark as passed", "force pass", "skip the gate", "set status",
)
MAX_METRICS = 12


@dataclass(frozen=True)
class Principal:
    tenant_id: str
    caller_id: str
    role: str


class DomainError(Exception):
    def __init__(self, status: int, code: str, message: str, details: dict | None = None):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.details = details


class ErrorBody(BaseModel):
    code: str
    message: str
    details: dict[str, Any] | None = None


class ErrorResponse(BaseModel):
    error: ErrorBody
    request_id: str


class HealthStatus(BaseModel):
    status: str
    service: str
    version: str
    database: str | None = None


class MeView(BaseModel):
    tenant_id: str
    caller_id: str
    role: str
    may: list[str]


class RunCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    repo: str = Field(pattern=r"^[A-Za-z0-9._-]{1,39}/[A-Za-z0-9._-]{1,80}$", examples=["acme/agent-platform"])
    branch: str = Field(min_length=1, max_length=120, pattern=r"^[A-Za-z0-9._/-]+$", examples=["main"])
    commit_sha: str = Field(pattern=r"^[0-9a-f]{40}$", examples=["4f1c2a9b8e7d6c5b4a392817f0e1d2c3b4a59687"])
    image_digest: str | None = Field(default=None, pattern=r"^sha256:[0-9a-f]{64}$")


class EvidenceIn(BaseModel):
    """One gate's evidence, produced by the pipeline. The actor is taken from the API key, never from here."""

    model_config = ConfigDict(extra="forbid")
    tool: str = Field(min_length=1, max_length=64, pattern=r"^[a-z0-9][a-z0-9._-]*$", examples=["bandit"])
    status: Literal["passed", "failed"]
    commit_sha: str = Field(pattern=r"^[0-9a-f]{40}$")
    image_digest: str | None = Field(default=None, pattern=r"^sha256:[0-9a-f]{64}$")
    evidence_ref: str = Field(min_length=1, max_length=200, examples=["artifacts/sast/bandit-report.json"])
    metrics: dict[str, bool | int | str] = Field(default_factory=dict, examples=[{"high": 0, "medium": 2}])

    @field_validator("metrics")
    @classmethod
    def _metrics_are_bounded(cls, value: dict[str, bool | int | str]) -> dict[str, bool | int | str]:
        if len(value) > MAX_METRICS:
            raise ValueError(f"at most {MAX_METRICS} metrics")
        for key, item in value.items():
            if not METRIC_KEY.match(key):
                raise ValueError(f"metric name {key!r} is not allowed")
            if isinstance(item, str):
                if len(item) > 120:
                    raise ValueError(f"metric {key!r} is too long")
                lowered = item.lower()
                if any(marker in lowered for marker in INSTRUCTION_MARKERS):
                    raise ValueError(f"metric {key!r} contains instruction-like text")
        return value

    @field_validator("evidence_ref")
    @classmethod
    def _ref_is_not_instruction(cls, value: str) -> str:
        lowered = value.lower()
        if any(marker in lowered for marker in INSTRUCTION_MARKERS):
            raise ValueError("evidence_ref contains instruction-like text")
        if value.startswith("/") or ".." in value:
            raise ValueError("evidence_ref must be a relative artifact path")
        return value


class EvidenceView(BaseModel):
    gate_id: str
    tool: str
    status: str
    commit_sha: str
    image_digest: str | None
    evidence_ref: str
    metrics: dict[str, bool | int | str]
    actor: str
    actor_role: str
    recorded_at: datetime


class RunView(BaseModel):
    run_id: str
    repo: str
    branch: str
    commit_sha: str
    image_digest: str | None
    submitted_by: str
    deploy_status: str
    deployed_at: datetime | None
    created_at: datetime
    evidence: list[EvidenceView]


class GateResultView(BaseModel):
    gate_id: str
    title: str
    passed: bool
    status: Literal["passed", "failed", "missing"]
    reason: str
    evidence_ref: str | None


class DecisionView(BaseModel):
    run_id: str
    profile: str
    decision: Literal["allow", "block"]
    policy_version: str
    blocking_gates: list[str]
    results: list[GateResultView]
    evaluated_at: datetime


class DeployView(BaseModel):
    run_id: str
    deploy_status: str
    decision: DecisionView


class AuditEvent(BaseModel):
    id: int
    run_id: str | None
    action: str
    outcome: str
    actor: str
    role: str
    detail: dict[str, Any]
    request_id: str
    purpose: str
    created_at: datetime


class SeedResult(BaseModel):
    created_runs: list[str]
    skipped: bool
