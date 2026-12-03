"""Gate: unit tests. Needs a minimum number of passing tests and zero failures."""

from ..base import CheckResult, EvidenceRecord, RunContext, failed, passed

GATE_ID = "unit_tests"
TITLE = "Unit tests"


def evaluate(evidence: EvidenceRecord, run: RunContext, thresholds: dict) -> CheckResult:
    if evidence.status != "passed":
        return failed(GATE_ID, "test job reported failure", evidence.evidence_ref)
    ran = int(evidence.metrics.get("passed", 0))
    failures = int(evidence.metrics.get("failed", 0))
    if failures:
        return failed(GATE_ID, f"{failures} test failures", evidence.evidence_ref)
    if ran < thresholds["min_unit_tests"]:
        return failed(GATE_ID, f"only {ran} tests passed; minimum is {thresholds['min_unit_tests']}", evidence.evidence_ref)
    return passed(GATE_ID, f"{ran} tests passed, none failed", evidence.evidence_ref)
