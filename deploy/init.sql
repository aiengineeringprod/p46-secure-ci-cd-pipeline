-- Reference schema for the p46 pipeline gate. The API creates the same tables on startup (SQLAlchemy create_all).
-- Every table carries tenant_id; every query filters on it.
CREATE TABLE IF NOT EXISTS pipeline_runs (
  tenant_id     VARCHAR(64)  NOT NULL,
  run_id        VARCHAR(36)  NOT NULL,
  repo          VARCHAR(128) NOT NULL,
  branch        VARCHAR(120) NOT NULL,
  commit_sha    VARCHAR(40)  NOT NULL,
  image_digest  VARCHAR(80),
  submitted_by  VARCHAR(64)  NOT NULL,
  deploy_status VARCHAR(16)  NOT NULL DEFAULT 'none',
  deployed_at   TIMESTAMPTZ,
  created_at    TIMESTAMPTZ  NOT NULL,
  PRIMARY KEY (tenant_id, run_id)
);
CREATE TABLE IF NOT EXISTS gate_evidence (
  id            SERIAL PRIMARY KEY,
  tenant_id     VARCHAR(64)  NOT NULL,
  run_id        VARCHAR(36)  NOT NULL,
  gate_id       VARCHAR(32)  NOT NULL,
  tool          VARCHAR(64)  NOT NULL,
  status        VARCHAR(16)  NOT NULL,
  commit_sha    VARCHAR(40)  NOT NULL,
  image_digest  VARCHAR(80),
  evidence_ref  VARCHAR(200) NOT NULL,
  metrics       JSONB        NOT NULL DEFAULT '{}'::jsonb,
  actor         VARCHAR(64)  NOT NULL,
  actor_role    VARCHAR(16)  NOT NULL,
  recorded_at   TIMESTAMPTZ  NOT NULL,
  CONSTRAINT uq_gate_evidence UNIQUE (tenant_id, run_id, gate_id)
);
CREATE INDEX IF NOT EXISTS ix_gate_evidence_tenant ON gate_evidence (tenant_id);
CREATE TABLE IF NOT EXISTS audit_events (
  id          SERIAL PRIMARY KEY,
  tenant_id   VARCHAR(64) NOT NULL,
  run_id      VARCHAR(36),
  action      VARCHAR(32) NOT NULL,
  outcome     VARCHAR(32) NOT NULL,
  actor       VARCHAR(64) NOT NULL,
  role        VARCHAR(16) NOT NULL,
  detail      JSONB       NOT NULL DEFAULT '{}'::jsonb,
  request_id  VARCHAR(64) NOT NULL DEFAULT '',
  purpose     VARCHAR(120) NOT NULL DEFAULT '',
  created_at  TIMESTAMPTZ NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_audit_events_tenant ON audit_events (tenant_id);
CREATE TABLE IF NOT EXISTS idempotency_records (
  tenant_id     VARCHAR(64)  NOT NULL,
  key           VARCHAR(128) NOT NULL,
  operation     VARCHAR(64)  NOT NULL,
  request_hash  VARCHAR(64)  NOT NULL,
  status_code   INTEGER      NOT NULL,
  response      JSONB        NOT NULL,
  created_at    TIMESTAMPTZ  NOT NULL,
  PRIMARY KEY (tenant_id, key)
);
