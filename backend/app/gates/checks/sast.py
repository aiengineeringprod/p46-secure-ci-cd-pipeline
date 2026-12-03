"""Gate: static application security testing (bandit or CodeQL). No high-severity findings are allowed."""

from ..base import CheckResult, EvidenceRecord, RunContext, failed, passed

GATE_ID = "sast"
TITLE = "Static analysis (SAST)"
ALLOWED_TOOLS = {"bandit", "codeql"}


def evaluate(evidence: EvidenceRecord, run: RunContext, thresholds: dict) -> CheckResult:
    if evidence.tool not in ALLOWED_TOOLS:
        return failed(GATE_ID, f"tool {evidence.tool!r} is not an approved SAST tool", evidence.evidence_ref)
    if evidence.status != "passed":
        return failed(GATE_ID, "SAST job reported failure", evidence.evidence_ref)
    high = int(evidence.metrics.get("high", 0))
    if high > thresholds["sast_max_high"]:
        return failed(GATE_ID, f"{high} high-severity findings", evidence.evidence_ref)
    return passed(GATE_ID, f"{evidence.tool}: no high-severity findings", evidence.evidence_ref)
