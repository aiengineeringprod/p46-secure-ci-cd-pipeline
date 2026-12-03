"""Gate: container build. The image digest must be content-addressed and match the run's digest."""

from ..base import CheckResult, EvidenceRecord, RunContext, failed, passed

GATE_ID = "container_build"
TITLE = "Container build"


def evaluate(evidence: EvidenceRecord, run: RunContext, thresholds: dict) -> CheckResult:
    if evidence.status != "passed":
        return failed(GATE_ID, "image build reported failure", evidence.evidence_ref)
    if not evidence.image_digest:
        return failed(GATE_ID, "build evidence has no image digest", evidence.evidence_ref)
    if run.image_digest and evidence.image_digest != run.image_digest:
        return failed(GATE_ID, "built image digest differs from the run's digest", evidence.evidence_ref)
    if not bool(evidence.metrics.get("non_root", False)):
        return failed(GATE_ID, "image does not declare a non-root user", evidence.evidence_ref)
    return passed(GATE_ID, "image built, pinned by digest, non-root", evidence.evidence_ref)
