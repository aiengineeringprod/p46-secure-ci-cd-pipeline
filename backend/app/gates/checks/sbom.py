"""Gate: software bill of materials. A CycloneDX SBOM must describe the same image digest."""

from ..base import CheckResult, EvidenceRecord, RunContext, failed, passed

GATE_ID = "sbom"
TITLE = "SBOM generation"


def evaluate(evidence: EvidenceRecord, run: RunContext, thresholds: dict) -> CheckResult:
    if evidence.status != "passed":
        return failed(GATE_ID, "SBOM job reported failure", evidence.evidence_ref)
    if evidence.metrics.get("format") != "cyclonedx-json":
        return failed(GATE_ID, "SBOM is not CycloneDX JSON", evidence.evidence_ref)
    components = int(evidence.metrics.get("components", 0))
    if components < 1:
        return failed(GATE_ID, "SBOM lists no components", evidence.evidence_ref)
    subject = evidence.metrics.get("subject_digest")
    if not evidence.image_digest or subject != evidence.image_digest:
        return failed(GATE_ID, "SBOM describes a different subject than the image", evidence.evidence_ref)
    return passed(GATE_ID, f"CycloneDX SBOM with {components} components", evidence.evidence_ref)
