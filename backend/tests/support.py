"""Builders for evidence and runs. Same values as backend/fixtures/runs.json, so tests and the demo agree."""

import copy
import json
import uuid
from pathlib import Path

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
COMMIT = "4f1c2a9b8e7d6c5b4a392817f0e1d2c3b4a59687"
OTHER_COMMIT = "9a8b7c6d5e4f3a2b1c0d9e8f7a6b5c4d3e2f1a0b"
DIGEST = "sha256:" + "a1b2c3d4" * 8
OTHER_DIGEST = "sha256:" + "b" * 64
ALL_GATES = ["lint", "unit_tests", "sast", "dependency_audit", "secret_scan", "container_build", "sbom", "signature", "approval"]
PR_GATES = ALL_GATES[:5]


def run_body(commit: str = COMMIT, digest: str | None = DIGEST, branch: str = "main") -> dict:
    body = {"repo": "acme/agent-platform", "branch": branch, "commit_sha": commit}
    if digest:
        body["image_digest"] = digest
    return body


def evidence_body(gate: str, commit: str = COMMIT, digest: str | None = DIGEST, **overrides) -> dict:
    """A passing evidence body for one gate. Overrides replace top-level keys (e.g. status, metrics)."""
    base = {
        "lint": {"tool": "ruff", "status": "passed", "commit_sha": commit, "evidence_ref": "artifacts/lint/ruff.txt",
                 "metrics": {"errors": 0}},
        "unit_tests": {"tool": "pytest", "status": "passed", "commit_sha": commit,
                       "evidence_ref": "artifacts/test/junit.xml", "metrics": {"passed": 84, "failed": 0}},
        "sast": {"tool": "bandit", "status": "passed", "commit_sha": commit, "evidence_ref": "artifacts/sast/bandit.json",
                 "metrics": {"high": 0, "medium": 2, "low": 5}},
        "dependency_audit": {"tool": "pip-audit", "status": "passed", "commit_sha": commit,
                             "evidence_ref": "artifacts/deps/pip-audit.json", "metrics": {"critical": 0, "high": 0}},
        "secret_scan": {"tool": "gitleaks", "status": "passed", "commit_sha": commit,
                        "evidence_ref": "artifacts/secrets/gitleaks.json", "metrics": {"findings": 0}},
        "container_build": {"tool": "docker-buildx", "status": "passed", "commit_sha": commit, "image_digest": digest,
                            "evidence_ref": "artifacts/image/build.json", "metrics": {"non_root": True}},
        "sbom": {"tool": "syft", "status": "passed", "commit_sha": commit, "image_digest": digest,
                 "evidence_ref": "artifacts/sbom/sbom.cdx.json",
                 "metrics": {"format": "cyclonedx-json", "components": 142, "subject_digest": digest}},
        "signature": {"tool": "cosign", "status": "passed", "commit_sha": commit, "image_digest": digest,
                      "evidence_ref": "artifacts/sign/cosign.bundle",
                      "metrics": {"verified": True, "signer_workflow": "release.yml", "subject_digest": digest}},
        "approval": {"tool": "manual-review", "status": "passed", "commit_sha": commit,
                     "evidence_ref": "artifacts/approval/review-1042.md", "metrics": {"approved_commit": commit}},
    }[gate]
    return {**copy.deepcopy(base), **overrides}


def scenarios() -> list[dict]:
    return json.loads((FIXTURES / "runs.json").read_text(encoding="utf-8"))["scenarios"]


def new_id() -> str:
    return f"idem-{uuid.uuid4()}"
