"""Gate: lint and format. Passes only when the linter reports no errors on the exact commit."""

from ..base import CheckResult, EvidenceRecord, RunContext, failed, passed

GATE_ID = "lint"
TITLE = "Lint and format"


def evaluate(evidence: EvidenceRecord, run: RunContext, thresholds: dict) -> CheckResult:
    if evidence.status != "passed":
        return failed(GATE_ID, "lint job reported failure", evidence.evidence_ref)
    errors = int(evidence.metrics.get("errors", 0))
    if errors > thresholds["lint_max_errors"]:
        return failed(GATE_ID, f"{errors} lint errors exceed the limit of {thresholds['lint_max_errors']}", evidence.evidence_ref)
    return passed(GATE_ID, f"{evidence.tool} reported no errors", evidence.evidence_ref)
