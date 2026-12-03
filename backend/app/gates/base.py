"""Shared shapes for gate checks. A check is a pure function of its evidence, the run and the policy."""

from dataclasses import dataclass
from typing import Any, Protocol


@dataclass(frozen=True)
class RunContext:
    run_id: str
    commit_sha: str
    image_digest: str | None
    submitted_by: str


@dataclass(frozen=True)
class EvidenceRecord:
    gate_id: str
    tool: str
    status: str
    commit_sha: str
    image_digest: str | None
    evidence_ref: str
    metrics: dict[str, Any]
    actor: str
    actor_role: str


@dataclass(frozen=True)
class CheckResult:
    gate_id: str
    passed: bool
    status: str  # passed | failed | missing
    reason: str
    evidence_ref: str | None


class GateCheck(Protocol):
    GATE_ID: str
    TITLE: str

    def evaluate(self, evidence: EvidenceRecord, run: RunContext, thresholds: dict) -> CheckResult: ...


def passed(gate_id: str, reason: str, evidence_ref: str | None) -> CheckResult:
    return CheckResult(gate_id, True, "passed", reason, evidence_ref)


def failed(gate_id: str, reason: str, evidence_ref: str | None) -> CheckResult:
    return CheckResult(gate_id, False, "failed", reason, evidence_ref)
