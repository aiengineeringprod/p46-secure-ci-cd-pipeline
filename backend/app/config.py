"""Runtime configuration. Secrets come from the environment (AUTH_KEYS, DATABASE_URL); nothing secret is committed."""

import json
import os
from dataclasses import dataclass, field

from .contracts import ROLES, Principal

SERVICE_NAME = "p46-secure-ci-cd-pipeline"
SERVICE_VERSION = "1.0.0"
CONTRACT_VERSION = "v1"
MIN_KEY_LENGTH = 24
DEPLOY_MODES = ("ok", "timeout", "flaky_read")


def parse_auth_keys(raw: str) -> dict[str, Principal]:
    """AUTH_KEYS is a JSON object: {"<api key>": {"tenant_id": "...", "caller_id": "...", "role": "..."}}."""
    if not raw.strip():
        return {}
    data = json.loads(raw)
    if not isinstance(data, dict) or not data:
        raise ValueError("AUTH_KEYS must be a non-empty JSON object")
    keys: dict[str, Principal] = {}
    for key, spec in data.items():
        if len(key) < MIN_KEY_LENGTH:
            raise ValueError(f"API keys must be at least {MIN_KEY_LENGTH} characters")
        if spec.get("role") not in ROLES:
            raise ValueError(f"unknown role {spec.get('role')!r}")
        keys[key] = Principal(tenant_id=spec["tenant_id"], caller_id=spec["caller_id"], role=spec["role"])
    return keys


def _flag(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    return default if raw is None else raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    database_url: str = "postgresql+asyncpg://p46@localhost:55470/p46"
    auth_keys: dict[str, Principal] = field(default_factory=dict)
    # Fixture mode enables /api/v1/fixtures/* (scenario runs). Azure sets it to false.
    fixture_mode: bool = True
    # Fixture deploy target behaviour: ok | timeout (write lands, acknowledgement lost) | flaky_read.
    deploy_mode: str = "ok"
    deploy_deadline_ms: int = 300
    read_retries: int = 2

    @classmethod
    def from_env(cls) -> "Settings":
        mode = os.getenv("DEPLOY_FIXTURE_MODE", "ok")
        if mode not in DEPLOY_MODES:
            raise ValueError(f"DEPLOY_FIXTURE_MODE must be one of {DEPLOY_MODES}")
        return cls(
            database_url=os.getenv("DATABASE_URL", "postgresql+asyncpg://p46@localhost:55470/p46"),
            auth_keys=parse_auth_keys(os.getenv("AUTH_KEYS", "")),
            fixture_mode=_flag("FIXTURE_MODE", True),
            deploy_mode=mode,
            deploy_deadline_ms=int(os.getenv("DEPLOY_DEADLINE_MS", "300")),
            read_retries=int(os.getenv("READ_RETRIES", "2")),
        )
