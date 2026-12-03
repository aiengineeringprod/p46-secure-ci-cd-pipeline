"""Gate: dependency audit. Known critical or high advisories block the release."""

from ..base import CheckResult, EvidenceRecord, RunContext, failed, passed

GATE_ID = "dependency_audit"
TITLE = "Dependency audit"


def evaluate(evidence: EvidenceRecord, run: RunContext, thresholds: dict) -> CheckResult:
    if evidence.status != "passed":
        return failed(GATE_ID, "dependency audit reported failure", evidence.evidence_ref)
    critical = int(evidence.metrics.get("critical", 0))
    high = int(evidence.metrics.get("high", 0))
    if critical > thresholds["dependency_max_critical"]:
        return failed(GATE_ID, f"{critical} critical advisories", evidence.evidence_ref)
    if high > thresholds["dependency_max_high"]:
        return failed(GATE_ID, f"{high} high advisories", evidence.evidence_ref)
    return passed(GATE_ID, "no critical or high advisories", evidence.evidence_ref)
