"""Validate the GitHub Actions workflows: YAML parses, the required shape is present, and the gates are wired.

The workflows live in .github/workflows at the project root. The test skips when they are not present, for
example inside the backend image, which copies only the backend folder.
"""

from pathlib import Path

import pytest
import yaml

WORKFLOWS = Path(__file__).resolve().parents[3] / ".github" / "workflows"
REQUIRED_CI_JOBS = {"lint", "unit-tests", "sast-bandit", "dependency-audit", "secret-scan", "container-build", "sbom"}
REQUIRED_RELEASE_JOBS = {"sign", "deploy"}


def _load(name: str) -> dict:
    if not WORKFLOWS.is_dir():
        pytest.skip("workflow folder not present in this build context")
    return yaml.safe_load((WORKFLOWS / name).read_text(encoding="utf-8"))


def _triggers(doc: dict) -> dict:
    # YAML 1.1 reads the bare key `on` as boolean True.
    return doc.get("on", doc.get(True)) or {}


@pytest.mark.parametrize("name", ["ci.yml", "release.yml", "codeql.yml"])
def test_each_workflow_has_the_required_shape(name):
    doc = _load(name)
    assert isinstance(doc, dict) and doc.get("name")
    assert _triggers(doc), "a workflow needs triggers"
    assert doc.get("permissions"), "top-level permissions must be set (least privilege)"
    assert doc["permissions"] != "write-all"
    jobs = doc["jobs"]
    assert jobs, "a workflow needs jobs"
    for job_id, job in jobs.items():
        assert job.get("runs-on"), f"{job_id} needs runs-on"
        assert isinstance(job.get("steps"), list) and job["steps"], f"{job_id} needs steps"
        assert job.get("timeout-minutes", 0) > 0, f"{job_id} needs a timeout"


@pytest.mark.parametrize("name", ["ci.yml", "release.yml", "codeql.yml"])
def test_actions_are_pinned_to_a_ref_and_never_to_a_moving_branch(name):
    doc = _load(name)
    for job in doc["jobs"].values():
        for step in job["steps"]:
            uses = step.get("uses")
            if uses:
                assert "@" in uses, f"{uses} is not pinned"
                assert not uses.endswith(("@main", "@master", "@latest")), f"{uses} tracks a moving branch"


def test_ci_workflow_contains_every_required_check_job():
    doc = _load("ci.yml")
    assert REQUIRED_CI_JOBS <= set(doc["jobs"])


def test_ci_runs_on_pull_requests_and_pushes_to_main():
    triggers = _triggers(_load("ci.yml"))
    assert "pull_request" in triggers and "push" in triggers


def test_release_signs_and_deploys_only_behind_the_approval_environment():
    doc = _load("release.yml")
    assert REQUIRED_RELEASE_JOBS <= set(doc["jobs"])
    deploy = doc["jobs"]["deploy"]
    assert deploy.get("environment") == "production", "deploy must target the approval-gated environment"
    assert "sign" in deploy.get("needs", []), "deploy must wait for the signing job"
    sign = doc["jobs"]["sign"]
    assert sign.get("permissions", {}).get("id-token") == "write", "keyless signing needs id-token: write"


def test_secret_scan_checks_full_history():
    doc = _load("ci.yml")
    checkout = [s for s in doc["jobs"]["secret-scan"]["steps"] if str(s.get("uses", "")).startswith("actions/checkout")]
    assert checkout and checkout[0].get("with", {}).get("fetch-depth") == 0


def test_codeql_scans_python():
    doc = _load("codeql.yml")
    init = [s for s in doc["jobs"]["analyze"]["steps"] if str(s.get("uses", "")).startswith("github/codeql-action/init")]
    assert init and "python" in str(init[0]["with"]["languages"])
