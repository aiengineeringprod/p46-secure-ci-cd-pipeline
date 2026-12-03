"""Each gate check is a pure function. These tests cover its pass, fail and boundary cases."""

import pytest

from app.gates.base import EvidenceRecord, RunContext
from app.gates.checks import CHECKS
from tests.support import COMMIT, DIGEST

THRESH = {
    "min_unit_tests": 1, "sast_max_high": 0, "dependency_max_high": 0, "dependency_max_critical": 0,
    "secret_max_findings": 0, "lint_max_errors": 0, "approval_roles": ["reviewer", "operator"],
    "signer_workflow": "release.yml",
}
RUN = RunContext("run-1", COMMIT, DIGEST, "ana-author")


def ev(gate, tool, metrics, *, status="passed", digest=None, actor="ci-pipeline", role="author", commit=COMMIT):
    return EvidenceRecord(gate, tool, status, commit, digest, "artifacts/x", metrics, actor, role)


CASES = [
    # gate, record, expected passed
    ("lint", ev("lint", "ruff", {"errors": 0}), True),
    ("lint", ev("lint", "ruff", {"errors": 1}), False),
    ("lint", ev("lint", "ruff", {}, status="failed"), False),
    ("unit_tests", ev("unit_tests", "pytest", {"passed": 1, "failed": 0}), True),
    ("unit_tests", ev("unit_tests", "pytest", {"passed": 0, "failed": 0}), False),  # boundary: minimum is 1
    ("unit_tests", ev("unit_tests", "pytest", {"passed": 50, "failed": 1}), False),
    ("sast", ev("sast", "bandit", {"high": 0}), True),
    ("sast", ev("sast", "bandit", {"high": 1}), False),
    ("sast", ev("sast", "semgrep", {"high": 0}), False),  # not an approved SAST tool
    ("dependency_audit", ev("dependency_audit", "pip-audit", {"critical": 0, "high": 0}), True),
    ("dependency_audit", ev("dependency_audit", "pip-audit", {"critical": 0, "high": 1}), False),
    ("dependency_audit", ev("dependency_audit", "pip-audit", {"critical": 1, "high": 0}), False),
    ("secret_scan", ev("secret_scan", "gitleaks", {"findings": 0}), True),
    ("secret_scan", ev("secret_scan", "gitleaks", {"findings": 1}), False),
    ("container_build", ev("container_build", "docker-buildx", {"non_root": True}, digest=DIGEST), True),
    ("container_build", ev("container_build", "docker-buildx", {"non_root": True}, digest=None), False),
    ("container_build", ev("container_build", "docker-buildx", {"non_root": False}, digest=DIGEST), False),
    ("container_build", ev("container_build", "docker-buildx", {"non_root": True}, digest="sha256:" + "c" * 64), False),
    ("sbom", ev("sbom", "syft", {"format": "cyclonedx-json", "components": 1, "subject_digest": DIGEST}, digest=DIGEST), True),
    ("sbom", ev("sbom", "syft", {"format": "spdx-json", "components": 9, "subject_digest": DIGEST}, digest=DIGEST), False),
    ("sbom", ev("sbom", "syft", {"format": "cyclonedx-json", "components": 0, "subject_digest": DIGEST}, digest=DIGEST), False),
    ("sbom", ev("sbom", "syft", {"format": "cyclonedx-json", "components": 3, "subject_digest": "sha256:" + "d" * 64}, digest=DIGEST), False),
    ("signature", ev("signature", "cosign", {"verified": True, "signer_workflow": "release.yml", "subject_digest": DIGEST}, digest=DIGEST), True),
    ("signature", ev("signature", "cosign", {"verified": False, "signer_workflow": "release.yml", "subject_digest": DIGEST}, digest=DIGEST), False),
    ("signature", ev("signature", "cosign", {"verified": True, "signer_workflow": "fork.yml", "subject_digest": DIGEST}, digest=DIGEST), False),
    ("approval", ev("approval", "manual-review", {"approved_commit": COMMIT}, actor="rey-reviewer", role="reviewer"), True),
    ("approval", ev("approval", "manual-review", {"approved_commit": COMMIT}, actor="ana-author", role="reviewer"), False),  # four eyes
    ("approval", ev("approval", "manual-review", {"approved_commit": COMMIT}, actor="bo-dev", role="author"), False),  # wrong role
    ("approval", ev("approval", "manual-review", {"approved_commit": "0" * 40}, actor="rey-reviewer", role="reviewer"), False),
    ("approval", ev("approval", "manual-review", {"approved_commit": COMMIT}, status="failed", actor="rey-reviewer", role="reviewer"), False),
]


@pytest.mark.parametrize(("gate", "record", "expected"), CASES, ids=[f"{g}-{i}" for i, (g, _, _) in enumerate(CASES)])
def test_each_gate_check_passes_or_fails_as_specified(gate, record, expected):
    result = CHECKS[gate].evaluate(record, RUN, THRESH)
    assert result.passed is expected, result.reason
    assert result.status == ("passed" if expected else "failed")
    assert result.reason


def test_registry_has_one_module_per_policy_gate():
    from app.policy.catalog import current_policy

    assert set(CHECKS) == set(current_policy().gates)
    for module in CHECKS.values():
        assert module.GATE_ID and module.TITLE
