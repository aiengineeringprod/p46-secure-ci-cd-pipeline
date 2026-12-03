"""Gate: human approval, four eyes. The approver is the authenticated actor of the approval record.

Three rules: the approver must hold an approving role, must not be the person who submitted the run, and must
have approved this exact commit. Any approver name written inside the evidence body is ignored.
"""

from ..base import CheckResult, EvidenceRecord, RunContext, failed, passed

GATE_ID = "approval"
TITLE = "Human approval (four eyes)"


def evaluate(evidence: EvidenceRecord, run: RunContext, thresholds: dict) -> CheckResult:
    if evidence.status != "passed":
        return failed(GATE_ID, "approval was recorded as rejected", evidence.evidence_ref)
    if evidence.actor_role not in thresholds["approval_roles"]:
        return failed(GATE_ID, f"role {evidence.actor_role!r} may not approve", evidence.evidence_ref)
    if evidence.actor == run.submitted_by:
        return failed(GATE_ID, "the submitter cannot approve their own run (four eyes)", evidence.evidence_ref)
    if evidence.metrics.get("approved_commit") != run.commit_sha:
        return failed(GATE_ID, "approval names a different commit", evidence.evidence_ref)
    return passed(GATE_ID, f"approved by {evidence.actor} ({evidence.actor_role})", evidence.evidence_ref)
