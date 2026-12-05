# Verification

## Current fixture Compose/browser release

Run date: 2026-12-05. Namespace: `ci-p46-e588837813a5`.
Source SHA-256: `0240771ff45cfc03b51b3d2c560271ea8cae3d0b662f904104b3d686ac2f697e`.
The fingerprint matched before/after verification.

| Check | Result |
|---|---|
| Compose configuration, image builds and readiness | passed |
| Backend tests, including workflow structural checks | **114 passed, zero skipped** |
| Frontend tests/build/type check | **19 passed, zero skipped** |
| Chromium browser scenarios | **4 passed, zero skipped** |
| Public readiness, OpenAPI and Swagger | passed; **15 paths** |
| Complete backend `ruff check app tests` | passed |
| Owned stack and temporary-volume cleanup | passed |

```bash
python3 .github/scripts/compose_ci.py --project-id p46 --browser
```

The test image now preserves the repository-relative workflow directory; the
11 formerly skipped workflow tests execute and missing workflow files fail explicitly.
Compose and the existing build/release workflow commands use the project-root
Docker context; environment files and dependency caches are excluded. Runtime
images do not include the test-stage workflow copies.

The standalone verifier exports fresh operator/author/reviewer/reader keys for the
configured operator's tenant. The authenticated browser scenario cannot silently
skip for missing credentials. It loads fixture pipeline runs and verifies the stage
track and gate table; the other scenarios verify refused credentials, Knowledge Base
menu order and seven-answer quiz grading.
The [working container screenshot](screenshots/container-pipeline.png) and
[JSON/log evidence](../../../quality/ci-checks/p46-browser-release/results.json)
are retained. Earlier screenshots below remain historical native captures.

This is fixture working-tree evidence, not a clean checkout or hosted Actions run.
Structural workflow tests do not execute CodeQL, dependency/secret scanning,
SBOM generation, signing or live deployment. Azure, external deployment targets,
collector queries, load thresholds and independent sign-off remain unverified.
Existing databases/volumes were preserved.

## Historical native evidence

Status key: **verified** = run in this environment and passing. **partial** = verified in part; the gap is listed. **not run** = not executed here.

## What was run

| Check | Result |
|---|---|
| Backend pytest (`backend/tests`, native PostgreSQL 17 on 127.0.0.1:55470, database `p46_test`) | 114 passed, 0 failed, 0 skipped |
| Backend ruff (`ruff check app tests`) | passed |
| Frontend `tsc --noEmit` (run in a colon-free mirror) | passed |
| Frontend Vitest (run in a colon-free mirror) | 19 passed in 3 files |
| Frontend `npm run build` (mirror) | passed |
| Playwright e2e (`node node_modules/@playwright/test/cli.js test`, 4 specs, against the live UI) | 4 passed |
| Playwright screenshots (`node scripts/screenshots.mjs`, against the live stack) | 11 captured; phone-width horizontal overflow 0px |
| Live API smoke: seed, evaluate, deny, deploy (curl) | verified: block names `sast`; all-passed run allowed and deployed |
| OpenAPI export to `api/openapi.json` | 15 paths, 16 operations, from the running app |
| GitHub workflow YAML shape and pinning (`backend/tests/unit/test_workflows.py`) | included in the 114 passing |
| Docker: `timeout 15 docker info` | no response (exit 1). Docker was not restarted. `docker compose config` and `docker compose up --build` were **not run**. |

The workspace path contains a colon, which breaks Vitest's jsdom suites and Vite tooling. Frontend `tsc`, Vitest, build, and the Playwright runs were therefore executed from a colon-free mirror in the scratch area. The source of truth is the project folder.

## Acceptance criteria (PRD section 12) mapped to tests

| # | Criterion | Evidence |
|---|---|---|
| 1 | Setup and execution work from a clean checkout using documented commands | **partial**. Native run verified (see "Native run" in README). Compose path not run (Docker unresponsive). |
| 2 | API contracts and configuration are versioned | `test_policy_endpoint_publishes_gates_profiles_and_thresholds` (policy_version), `test_policy_is_versioned_and_consistent`, `test_openapi_has_summaries_and_examples_for_every_operation`; `api/openapi.json` |
| 3 | At least 10 positive, negative and boundary tests | Dozens across `tests/unit/test_gate_checks.py` (boundary: unit_tests minimum 0 vs 1, one-high SAST, 12-metric limit), `test_contracts_and_config.py` (`test_metric_count_boundary_is_inclusive`, malformed evidence parametrized over 13 cases), `tests/integration/test_api.py`, `tests/adversarial/` |
| 4 | Authorization and tenant isolation tests pass | `test_reader_cannot_create_a_run`, `test_an_author_cannot_record_an_approval`, `test_a_reader_cannot_deploy_even_with_every_gate_passed`, `test_another_tenant_cannot_read_or_decide_a_run`, `test_another_tenant_cannot_see_the_audit_trail_of_a_run`, `test_a_tenant_in_the_body_is_not_trusted`, `test_a_forged_key_is_refused_without_revealing_which_keys_exist` |
| 5 | Timeout, retry and unknown-outcome behaviour demonstrated | `test_a_lost_deploy_acknowledgement_is_unknown_and_not_retried`, `test_reconcile_retries_a_transient_read_and_then_resolves`, `test_read_retries_are_bounded_and_then_raise`, `test_a_write_timeout_is_an_unknown_outcome_and_not_retried`, `test_timeout_mode_lands_the_write_but_never_acknowledges_it` |
| 6 | Traces and operational metrics are queryable | `/metrics` requires a key and is tested (`test_metrics_require_a_key`); spans `policy.evaluate` and `deploy.write` are created in `service.py`. **Gap:** no test reads the spans; Jaeger was not started. |
| 7 | README includes architecture, local run, test, security and troubleshooting | `README.md`, `docs/architecture.md` |
| 8 | Known limitations and deferred production controls are documented | `README.md` "Limits and deferred controls", ADR 0002 consequences |

## Functional requirements (PRD section 5) mapped to tests

| FR | Evidence |
|---|---|
| 1 validated request with tenant, caller, purpose, correlation | `RunCreate`, `EvidenceIn` (extra=forbid), `X-Request-ID` and `X-Request-Purpose` middleware; audit rows carry request_id and purpose |
| 2 explicit versioned contracts | `policy/required_gates.json` `policy_version`; `GET /api/v1/policy` |
| 3 validate model or external proposals before use | `test_malformed_or_hostile_evidence_is_refused`, `test_instruction_like_text_in_evidence_is_refused`, `test_path_traversal_in_an_evidence_reference_is_refused` |
| 4 deadlines, budgets, retry limits, cancellation | `deploy_deadline_ms` (`test_timeout_mode...`), `read_retries` (`test_read_retries_are_bounded...`) |
| 5 persisted state for idempotency, recovery, audit | `test_a_repeated_create_with_the_same_key_replays_the_same_run`, `test_the_same_key_with_a_different_body_is_refused`, `test_the_audit_trail_records_refused_and_applied_attempts` |
| 6 structured result with evidence references and error codes | error envelope in `main.py`; `DecisionView.results[].evidence_ref`; `gate_failed`, `unknown_remote_outcome` |
| 7 health, readiness, metrics | `test_health_live_and_ready_report_the_service`, `test_metrics_require_a_key` |
| 8 deterministic fixtures and replayable scenarios | `fixtures/runs.json` (8 scenarios); `test_seeded_scenarios_reach_their_expected_decisions` |

## Gate behaviour required by the brief

- **A run missing a required gate is blocked:** `test_a_run_missing_any_required_gate_is_blocked` (parametrized over sast, signature, approval, lint), `test_deploy_with_a_missing_required_gate_is_refused_with_no_side_effect`, and the `missing-sast` scenario.
- **A run with every gate passed is allowed:** `test_deploy_profile_with_every_gate_passed_is_allowed`, `test_a_run_with_every_gate_passed_is_allowed_and_deployed`, and the `all-gates-passed` scenario.
- **Evidence from another commit is blocked:** `test_evidence_bound_to_another_commit_blocks_even_when_it_passed` and the `stale-signature` scenario.
- **Four eyes:** `test_the_submitter_cannot_approve_their_own_run_through_the_api`, `test_approval` cases in `test_gate_checks.py`.

## Not verified during the historical native run

- Docker Compose: not run (engine unresponsive). `docker compose config`, `up --build`, and the `/health/ready` check through the containers were not executed. The Dockerfiles were not built.
- Azure: not reachable. Live Azure OpenAI, Container Apps and PostgreSQL Flexible Server were not used. Bicep was not deployed or validated with `az bicep build`.
- GitHub Actions: the workflows were validated structurally (YAML parses, required jobs, pinned actions, permissions, the `production` environment, keyless signing step). They were not executed on GitHub, and the gitleaks, CodeQL, anchore/sbom and cosign steps were not run. The `ci.yml` path `.github/workflows` sits under this project folder and must be moved to a repository root to run.
- Load and latency: no p50/p95/p99 measurements were taken.
- Jaeger/OTLP export: not started; spans are created but not exported in this run.
- Process control: one `pkill -f "uvicorn app.main:app"` was run during the session with a pattern that could match other projects' processes. It was not verified whether it stopped any process outside this project. Other uvicorn processes (ports 8247, 8249) were still running afterwards and were left alone.
