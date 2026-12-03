"""Fixture deploy target. It stands in for the environment a release is deployed to.

Modes model real failure shapes. ok: the write lands and is acknowledged. timeout: the write lands but the
acknowledgement never arrives, so the caller sees an unknown outcome. flaky_read: the first status read fails
transiently, so reconciliation must use bounded retries.
"""

import asyncio


class TransientReadError(Exception):
    """A status read failed in a way that is safe to retry."""


class FixtureDeployTarget:
    def __init__(self, mode: str = "ok"):
        self.mode = mode
        self.landed: dict[str, str] = {}
        self._reads = 0

    async def deploy(self, tenant_id: str, run_id: str, image_digest: str) -> None:
        self.landed[f"{tenant_id}/{run_id}"] = image_digest
        if self.mode == "timeout":
            # The write has landed; the acknowledgement is lost. The caller's deadline fires.
            await asyncio.sleep(3600)

    async def has(self, tenant_id: str, run_id: str) -> bool:
        self._reads += 1
        if self.mode == "flaky_read" and self._reads == 1:
            raise TransientReadError("status read failed transiently")
        return f"{tenant_id}/{run_id}" in self.landed
