# Architecture: p46 secure CI/CD pipeline gate

## Components

```mermaid
flowchart LR
  CI[GitHub Actions: ci.yml, codeql.yml] -->|evidence per gate| API
  UI[React UI] -->|X-API-Key via nginx /api| API
  API[FastAPI gate API] --> POL[(policy/required_gates.json)]
  API --> ENG[gates/engine.py]
  ENG --> CHK[gates/checks/*.py, one file per gate]
  API --> DB[(PostgreSQL: runs, evidence, audit, idempotency)]
  API --> TGT[FixtureDeployTarget]
  REL[GitHub Actions: release.yml] -->|evaluate, then deploy| API
  REL -->|environment: production, required reviewers| APP[approval]
```

- **Ingress** (`main.py`): API-key authentication maps a key to tenant, caller and role. The body never supplies identity.
- **Service** (`service.py`): runs, evidence, decisions, the approval-gated deploy, reconciliation and audit. It is the only place that writes.
- **Policy engine** (`gates/engine.py`): for one profile, a missing gate blocks, evidence bound to another commit blocks, and each gate's own check decides. Allow needs every required gate to pass.
- **Gate checks** (`gates/checks/`): one module per gate: lint, unit_tests, sast, dependency_audit, secret_scan, container_build, sbom, signature, approval.
- **Policy file** (`policy/required_gates.json`): gate order, profiles, thresholds, policy version and the signer identity allowed to sign.
- **Deploy target** (`deploy/target.py`): a fixture environment with modes ok, timeout and flaky_read.
- **Resilience** (`resilience.py`): deadlines; bounded retries for reads only; a single write attempt whose timeout becomes `unknown_remote_outcome`.

## Deploy sequence

1. Operator calls `POST .../deploy` with an Idempotency-Key.
2. The run row is locked (`SELECT ... FOR UPDATE`), so two deploys cannot interleave.
3. The deploy profile is evaluated again at this moment.
4. Block: 422 `gate_failed`, no side effect, audit `refused`.
5. Allow: one write with a deadline. Success: `deployed`. Timeout: `unknown`, 502, audit `unknown_outcome`.
6. `reconcile` reads the target with bounded retries and resolves `unknown` to `deployed` or `none`.

## Data

All tables carry `tenant_id`. Evidence is one row per gate per run, unique on (tenant, run, gate). The audit table is append-only in application code: only inserts are written.

## Pipeline

`.github/workflows/ci.yml` runs lint, unit tests and the frontend build, SAST (bandit), dependency audit (pip-audit), secret scanning (gitleaks with full history), container build, and SBOM (CycloneDX). `codeql.yml` runs CodeQL for Python. `release.yml` signs the SBOM with keyless cosign, evaluates the deploy profile, and deploys only through the `production` environment after a required reviewer approves.

## Observability

OpenTelemetry spans: `policy.evaluate` (profile, gate count, decision) and `deploy.write`. Prometheus counters: `p46_gate_results`, `p46_policy_decisions`, `p46_deploy_attempts`, `p46_unknown_outcomes`, `p46_read_retries`, `p46_idempotent_replays`, `p46_http_requests`. Labels never carry evidence content or caller identities.

## Standards alignment

- OWASP LLM Top 10 relevance: untrusted pipeline text (LLM01 prompt-injection style input) is refused before policy logic; metrics and references are size-limited.
- NIST AI RMF: measure and manage through versioned policy, audit and reconciliation.
- SLSA-style provenance: commit binding, digest binding for SBOM and signature, and a named signer identity.
