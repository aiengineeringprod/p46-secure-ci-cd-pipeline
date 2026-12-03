"""Gate: artifact signature. Must verify, and the signer must be the release workflow named by policy."""

from ..base import CheckResult, EvidenceRecord, RunContext, failed, passed

GATE_ID = "signature"
TITLE = "Artifact signature"


def evaluate(evidence: EvidenceRecord, run: RunContext, thresholds: dict) -> CheckResult:
    if evidence.status != "passed":
        return failed(GATE_ID, "signing step reported failure", evidence.evidence_ref)
    if not bool(evidence.metrics.get("verified", False)):
        return failed(GATE_ID, "signature did not verify", evidence.evidence_ref)
    if evidence.metrics.get("signer_workflow") != thresholds["signer_workflow"]:
        return failed(GATE_ID, "signer is not the approved release workflow", evidence.evidence_ref)
    if not evidence.image_digest or evidence.metrics.get("subject_digest") != evidence.image_digest:
        return failed(GATE_ID, "signature covers a different digest than the image", evidence.evidence_ref)
    return passed(GATE_ID, "signature verified for the release workflow", evidence.evidence_ref)
