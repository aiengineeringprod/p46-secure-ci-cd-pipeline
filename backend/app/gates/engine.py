"""The policy engine. It checks a run's evidence against one profile's required gates.

Rules, applied in profile order:
1. A required gate with no evidence is missing, and the run is blocked.
2. Evidence bound to another commit is refused, whatever its result said (provenance).
3. Otherwise the gate's own check decides.
A run is allowed only when every required gate passes. Nothing else can allow it.
"""

from datetime import UTC, datetime

from ..policy.catalog import Policy
from .base import CheckResult, EvidenceRecord, RunContext, failed
from .checks import CHECKS


def evaluate_profile(
    policy: Policy,
    profile: str,
    run: RunContext,
    evidence: dict[str, EvidenceRecord],
) -> dict:
    if profile not in policy.profiles:
        raise KeyError(profile)
    thresholds = dict(policy.thresholds, signer_workflow=policy.signer_workflow)
    results: list[CheckResult] = []
    for gate_id in policy.profile_gates(profile):
        record = evidence.get(gate_id)
        if record is None:
            results.append(CheckResult(gate_id, False, "missing", "no evidence recorded for this gate", None))
            continue
        if record.commit_sha != run.commit_sha:
            results.append(failed(gate_id, f"evidence is bound to commit {record.commit_sha[:12]}, not this run", record.evidence_ref))
            continue
        results.append(CHECKS[gate_id].evaluate(record, run, thresholds))
    blocking = [result.gate_id for result in results if not result.passed]
    return {
        "profile": profile,
        "decision": "block" if blocking else "allow",
        "policy_version": policy.version,
        "blocking_gates": blocking,
        "results": [
            {"gate_id": r.gate_id, "title": policy.gates[r.gate_id].title, "passed": r.passed,
             "status": r.status, "reason": r.reason, "evidence_ref": r.evidence_ref}
            for r in results
        ],
        "evaluated_at": datetime.now(UTC),
    }
