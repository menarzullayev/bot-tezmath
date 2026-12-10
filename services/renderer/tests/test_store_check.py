"""Renderer readiness is the object store check: a hung or failing store is not ready."""

import asyncio

import pytest

from tezmath_renderer.modules.rendering.infrastructure import s3
from tezmath_renderer.shared import observability


async def test_a_hung_store_check_times_out_and_marks_down(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(s3, "STORE_TIMEOUT_S", 0.05)

    def hung_head_bucket() -> None:
        import time

        time.sleep(0.5)

    monkeypatch.setattr(s3, "_head_bucket", hung_head_bucket)
    assert await asyncio.wait_for(s3.check_live(), timeout=5) is False
    assert not observability.is_ready()


async def test_a_failing_store_check_marks_down(monkeypatch: pytest.MonkeyPatch) -> None:
    def refused() -> None:
        raise ConnectionError("store refused")

    monkeypatch.setattr(s3, "_head_bucket", refused)
    assert await s3.check_live() is False
    assert not observability.is_ready()


async def test_a_passing_store_check_marks_ready(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(s3, "_head_bucket", lambda: None)
    try:
        assert await s3.check_live() is True
        assert observability.is_ready()
    finally:
        observability.mark_store_down()
