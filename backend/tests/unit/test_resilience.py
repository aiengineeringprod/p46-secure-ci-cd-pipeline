"""Deadlines, bounded read retries and unknown-outcome handling."""

import asyncio

import pytest

from app.deploy.target import FixtureDeployTarget, TransientReadError
from app.resilience import UnknownRemoteOutcome, read_with_retries, write_once


async def test_read_retries_are_bounded_and_then_raise():
    calls = {"n": 0}

    async def always_transient():
        calls["n"] += 1
        raise TransientReadError("down")

    with pytest.raises(TransientReadError):
        await read_with_retries(always_transient, deadline_s=1, retries=2, transient=(TransientReadError,), backoff_s=0)
    assert calls["n"] == 3  # one attempt plus two retries


async def test_read_succeeds_after_a_transient_failure():
    target = FixtureDeployTarget("flaky_read")
    value, attempts = await read_with_retries(
        lambda: target.has("acme", "r1"), deadline_s=1, retries=2, transient=(TransientReadError,), backoff_s=0,
    )
    assert value is False
    assert attempts == 2


async def test_a_write_timeout_is_an_unknown_outcome_and_not_retried():
    calls = {"n": 0}

    async def slow_write():
        calls["n"] += 1
        await asyncio.sleep(5)

    with pytest.raises(UnknownRemoteOutcome):
        await write_once(slow_write, deadline_s=0.05)
    assert calls["n"] == 1


async def test_timeout_mode_lands_the_write_but_never_acknowledges_it():
    target = FixtureDeployTarget("timeout")
    with pytest.raises(UnknownRemoteOutcome):
        await write_once(lambda: target.deploy("acme", "r1", "sha256:" + "a" * 64), deadline_s=0.05)
    assert await target.has("acme", "r1") is True
