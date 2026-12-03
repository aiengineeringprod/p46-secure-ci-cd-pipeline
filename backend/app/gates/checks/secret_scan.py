"""Gate: secret scanning. Any committed secret blocks the run, whatever its severity."""

from ..base import CheckResult, EvidenceRecord, RunContext, failed, passed

GATE_ID = "secret_scan"
TITLE = "Secret scanning"


def evaluate(evidence: EvidenceRecord, run: RunContext, thresholds: dict) -> CheckResult:
    if evidence.status != "passed":
        return failed(GATE_ID, "secret scan reported failure", evidence.evidence_ref)
    findings = int(evidence.metrics.get("findings", 0))
    if findings > thresholds["secret_max_findings"]:
        return failed(GATE_ID, f"{findings} secret findings; rotate and remove them first", evidence.evidence_ref)
    return passed(GATE_ID, "no secrets detected in the commit", evidence.evidence_ref)
