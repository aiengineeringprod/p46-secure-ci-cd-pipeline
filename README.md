# P46: Secure CI/CD pipeline gate for agent releases

## Run with Docker Compose (primary path)

```bash
cd p46-secure-ci-cd-pipeline
cp .env.example .env        # then set POSTGRES_PASSWORD and four AUTH_KEYS (openssl rand -hex 32 each)
docker compose up --build -d
curl http://127.0.0.1:8246/health/ready
open http://127.0.0.1:5246  # paste the operator key from .env, then click "Load scenario runs"
```

- UI: http://127.0.0.1:5246 · API: http://127.0.0.1:8246 · Swagger: http://127.0.0.1:8246/docs · Jaeger: http://127.0.0.1:16746
- Tests in containers: `docker compose --profile test run --rm api-tests` and `docker compose --profile test run --rm ui-tests`.

**Verification:** the original native build did not run Compose while Docker was unavailable.
See [the verification report](docs/verification.md) for newer isolated fixture container evidence.

## Screenshots

Current fixture Compose browser capture: [connected pipeline and deploy gates](docs/screenshots/container-pipeline.png).
API images build from the project root with `-f backend/Dockerfile`. The test
image includes repository-relative workflow files, so workflow tests cannot
silently skip; local environment files and dependency caches are excluded.

| | |
|---|---|
| ![Pipeline run, all gates passed](docs/screenshots/01-pipeline-all-gates-passed.png) | ![Pipeline run blocked](docs/screenshots/02-pipeline-blocked.png) |
| ![Gate policy and scenarios](docs/screenshots/03-gate-policy.png) | ![About this project](docs/screenshots/04-about.png) |
| ![Code Explained](docs/screenshots/05-code-explained.png) | ![Tools and frameworks](docs/screenshots/06-tools.png) |
| ![Term glossary](docs/screenshots/07-glossary.png) | ![API Explorer](docs/screenshots/08-api-explorer.png) |
| ![Check My Understanding](docs/screenshots/09-check-my-understanding.png) | ![Phone width pipeline](docs/screenshots/10-mobile-pipeline.png) |

The connect gate is in [00-connect-gate.png](docs/screenshots/00-connect-gate.png).

## What it does

A pipeline run carries evidence from nine gates: lint, unit tests, SAST, dependency audit, secret scanning, container build, SBOM, signature and human approval. The policy engine checks that evidence against the commit being released and returns allow or block. A block names every failing or missing gate.

- A required gate with no evidence blocks the run.
- Evidence bound to another commit blocks, even when it says passed.
- The approval is the authenticated reviewer's, must differ from the submitter, and must name the same commit.
- Only an operator can deploy, and only when the deploy profile allows. A refused deploy changes nothing and is audited.
- A lost deploy acknowledgement is an unknown outcome (502). It is not retried. Reconcile reads the target with bounded retries.

Pull requests use the fast profile (lint, tests, SAST, dependency audit, secrets). Deploy uses every gate.

## Native run (used for verification here)

Requires Python 3.11+, Node 22, and PostgreSQL 16 or 17.

```bash
# database
createdb -h 127.0.0.1 -p 55470 -U p46 p46
# API
cd backend && python -m venv .venv && . .venv/bin/activate && pip install ".[test]"
DATABASE_URL=postgresql+asyncpg://p46@127.0.0.1:55470/p46 AUTH_KEYS='...from .env...' \
  uvicorn app.main:app --host 127.0.0.1 --port 8246
# UI
cd ../frontend && npm ci && npm run build && P46_API_URL=http://127.0.0.1:8246 \
  node node_modules/vite/bin/vite.js preview --host 127.0.0.1 --port 5246 --strictPort
```

## Tests

```bash
# backend: needs a database whose name contains p46_test
TEST_DATABASE_URL=postgresql+asyncpg://p46@127.0.0.1:55470/p46_test python -m pytest -q   # from backend/
# frontend
node node_modules/typescript/bin/tsc --noEmit && node node_modules/vitest/vitest.mjs run  # from frontend/
# e2e and screenshots (need the stack running and P46_OPERATOR_KEY set)
node node_modules/@playwright/test/cli.js test
node scripts/screenshots.mjs
```

Backend tests: 114 passing (unit, integration, adversarial, workflow YAML). Frontend: 19 passing. Per-criterion mapping is in [docs/verification.md](docs/verification.md).

## Layout

- `backend/app/gates/checks/`: one module per gate. `gates/engine.py`: the decision. `policy/required_gates.json`: order, profiles, thresholds.
- `backend/app/service.py`: runs, evidence, deploy, reconcile, audit. `backend/app/main.py`: routes.
- `.github/workflows/`: `ci.yml`, `codeql.yml`, `release.yml`. These run only when this folder is the repository root (or the files are moved to the root).
- `deploy/`: schema and Azure Bicep reference. `docs/`: architecture, verification, ADRs.

## Security

- API keys are read from `.env` (never committed; `.gitignore` covers it). `.env.example` has placeholders only.
- Identity comes from the key. Tenant and role are never read from the body. Unknown body fields are refused.
- Untrusted pipeline text: instruction-like phrases and path traversal in metrics or references are refused by the contract.
- Read paths are tenant-scoped; cross-tenant lookups return 404.
- The Knowledge Base source endpoint is an allowlist.
- Workflows pin actions to a ref, set least-privilege permissions, and sign the SBOM keyless. The deploy job waits for the `production` environment's required reviewer.

## Troubleshooting

- **`AUTH_KEYS` error at startup:** each key must be at least 24 characters and valid JSON, and each role must be one of reader, author, reviewer, operator.
- **`/health/ready` returns 503:** the database is not reachable at `DATABASE_URL`. Check the port (Compose: internal `db:5432`; native: 55470).
- **Deploy returns 422 `gate_failed`:** read the `details.decision.results` list. Nothing was deployed, and the refusal is in the audit trail.
- **Deploy returns 502 `unknown_remote_outcome`:** do not redeploy. Call `POST /api/v1/pipeline/runs/{id}/reconcile`.
- **Vitest or Vite errors with the workspace path:** the path contains a colon. Run frontend tooling from a copy in a colon-free path.
- **Screenshot script exits with code 2:** set `P46_OPERATOR_KEY`.

## Limits and deferred controls

- Fixture deploy target only. No real environment is deployed to.
- Fixture evidence only in the seeded runs. Real evidence must come from CI with API keys stored as GitHub secrets (`P46_READER_KEY`, `P46_OPERATOR_KEY`), which the workflows reference but this repo does not provide.
- No registry push, so keyless signing signs the SBOM blob rather than a pushed image digest.
- Four-eyes assumes separate accounts. A person with two keys can defeat it; GitHub required reviewers are the control for that.
- Rate limiting, per-tenant quotas and key rotation are not implemented.
- Live Azure OpenAI is not used: the service makes no model calls.
- Load and latency benchmarks were not run.

<!-- COMPOSE_CI:START -->
## Portable Compose CI

The [Compose CI workflow](.github/workflows/compose-ci.yml) runs on pull requests,
pushes to `main`/`master`, and manual dispatch. It builds images, executes backend
and frontend tests, starts a fresh fixture stack, and checks readiness, OpenAPI
and Swagger through the UI proxy.
This project also runs Playwright scenarios; install frontend dependencies and Chromium before running locally.

Run the same checks from this project directory:

```bash
python3 .github/scripts/compose_ci.py --project-id p46 --browser
```

CI generates temporary credentials from `.env.example`; it does not read or
overwrite your `.env`. It removes only its own temporary Compose stack and volumes.
Safe summaries, redacted logs and available browser screenshots are written to
`ci-artifacts/` (git-ignored). No Azure credentials or paid model calls are required.

Workflow presence/configuration validation is not a hosted CI success claim,
live Azure verification or production certification.
<!-- COMPOSE_CI:END -->
