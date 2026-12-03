"""The policy engine: a run with a missing required gate is blocked, and a run with every gate passed is allowed."""

import pytest

from app.gates.base import EvidenceRecord, RunContext
from app.gates.engine import evaluate_profile
from app.policy.catalog import current_policy
from tests.support import COMMIT, DIGEST, OTHER_COMMIT, evidence_body

POLICY = current_policy()
RUN = RunContext("run-1", COMMIT, DIGEST, "ana-author")


def records(gates, *, commit=COMMIT, **overrides) -> dict[str, EvidenceRecord]:
    out = {}
    for gate in gates:
        body = evidence_body(gate, commit=commit, digest=DIGEST, **overrides.get(gate, {}))
        actor, role = ("rey-reviewer", "reviewer") if gate == "approval" else ("ci-pipeline", "author")
        out[gate] = EvidenceRecord(gate, body["tool"], body["status"], body["commit_sha"], body.get("image_digest"),
                                   body["evidence_ref"], body["metrics"], actor, role)
    return out


def test_deploy_profile_with_every_gate_passed_is_allowed():
    decision = evaluate_profile(POLICY, "deploy", RUN, records(POLICY.profile_gates("deploy")))
    assert decision["decision"] == "allow"
    assert decision["blocking_gates"] == []
    assert all(r["passed"] for r in decision["results"])


@pytest.mark.parametrize("missing", ["sast", "signature", "approval", "lint"])
def test_a_run_missing_any_required_gate_is_blocked(missing):
    gates = [g for g in POLICY.profile_gates("deploy") if g != missing]
    decision = evaluate_profile(POLICY, "deploy", RUN, records(gates))
    assert decision["decision"] == "block"
    assert missing in decision["blocking_gates"]
    missing_result = next(r for r in decision["results"] if r["gate_id"] == missing)
    assert missing_result["status"] == "missing"


def test_evidence_bound_to_another_commit_blocks_even_when_it_passed():
    evidence = records(POLICY.profile_gates("deploy"))
    evidence["signature"] = evidence["signature"].__class__(**{**evidence["signature"].__dict__, "commit_sha": OTHER_COMMIT})
    decision = evaluate_profile(POLICY, "deploy", RUN, evidence)
    assert decision["decision"] == "block"
    assert "signature" in decision["blocking_gates"]
    assert "not this run" in next(r for r in decision["results"] if r["gate_id"] == "signature")["reason"]


def test_pull_request_profile_does_not_require_release_gates():
    decision = evaluate_profile(POLICY, "pull_request", RUN, records(POLICY.profile_gates("pull_request")))
    assert decision["decision"] == "allow"
    assert "signature" not in [r["gate_id"] for r in decision["results"]]


def test_unknown_profile_is_refused():
    with pytest.raises(KeyError):
        evaluate_profile(POLICY, "production-by-hand", RUN, {})


def test_one_failing_gate_is_enough_to_block():
    evidence = records(POLICY.profile_gates("deploy"), sast={"status": "failed"})
    decision = evaluate_profile(POLICY, "deploy", RUN, evidence)
    assert decision["decision"] == "block"
    assert decision["blocking_gates"] == ["sast"]


def test_policy_is_versioned_and_consistent():
    assert POLICY.version
    for name in POLICY.profiles:
        for gate in POLICY.profile_gates(name):
            assert gate in POLICY.gates
    assert "approval" in POLICY.profile_gates("deploy")
    assert "approval" not in POLICY.profile_gates("pull_request")
