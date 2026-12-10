"""Observability rules for the worker (0008.11c, 0008.76): red tests for this PR.

They fail on main before the fix: the Sentry guard, a live database check, the heartbeat that
follows readiness and runs without a key, a busy probe port that does not stop the worker, and the
request context kept on error.
"""

import asyncio
import logging
import socket
import uuid
from collections.abc import Iterator
from typing import Any

import pytest
import sentry_sdk
from sentry_sdk import Transport
from sentry_sdk.envelope import Envelope

from tezmath_notification.runtime import health
from tezmath_notification.shared import db, observability
from tezmath_notification.shared.context_aiohttp import aiohttp_log_context

DSN = "https://public@o0.ingest.sentry.io/1"
stdlib_log = logging.getLogger("tezmath_notification.sentry_guard_test")


class _Capture(Transport):
    def __init__(self) -> None:
        super().__init__()
        self.envelopes: list[Envelope] = []

    def capture_envelope(self, envelope: Envelope) -> None:
        self.envelopes.append(envelope)


@pytest.fixture
def capture(monkeypatch: pytest.MonkeyPatch) -> Iterator[_Capture]:
    transport = _Capture()
    real_init = sentry_sdk.init

    def init_with_capture(**kwargs: Any) -> None:
        kwargs["transport"] = transport
        real_init(**kwargs)

    monkeypatch.setattr(sentry_sdk, "init", init_with_capture)
    observability.init_sentry(DSN)
    yield transport
    sentry_sdk.get_client().close()
    sentry_sdk.init()  # drop the test client so later tests log through no transport


def _handler(message_text: str, user_name: str, token: str) -> None:
    # The locals hold the private values; sentry-sdk 3 used to send them with the frame.
    if message_text and user_name and token:
        raise ValueError("handler failed")


def test_logged_error_sends_one_clean_event(capture: _Capture) -> None:
    text = f"private-message-{uuid.uuid4().hex}"
    name = f"user-name-{uuid.uuid4().hex}"
    token = f"{uuid.uuid4().int % 10**9}:{uuid.uuid4().hex}"
    try:
        _handler(text, name, token)
    except ValueError:
        stdlib_log.exception("handler failed")
    sentry_sdk.flush(timeout=5)
    events = [item for env in capture.envelopes for item in env.items if item.type == "event"]
    assert len(events) == 1
    data = b"".join(env.serialize() for env in capture.envelopes).decode("utf-8", "replace")
    for value in (text, name, token):
        assert value not in data


async def test_a_hung_live_database_check_times_out_and_marks_down(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(db, "DB_TIMEOUT_S", 0.05)

    async def hung_engine() -> Any:
        await asyncio.sleep(3600)

    monkeypatch.setattr(db, "get_engine", hung_engine)
    assert await asyncio.wait_for(db.check_live(), timeout=5) is False
    assert not observability.is_ready()


async def test_the_heartbeat_pings_fail_when_the_database_is_down_and_runs_without_a_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sent: list[str] = []
    checks: list[int] = []

    async def fake_send(url: str) -> None:
        sent.append(url)

    answers = iter([True, False, True])

    async def check_db() -> bool:
        checks.append(1)
        return next(answers)

    monkeypatch.setattr(health, "_send_ping", fake_send)
    task = asyncio.create_task(
        health.heartbeat_loop("KEY", "notification-worker", check_db=check_db, interval_s=0.001)
    )
    await asyncio.sleep(0.05)
    task.cancel()
    assert sent[1:4] == [
        health.heartbeat_url("KEY", "notification-worker"),
        health.heartbeat_url("KEY", "notification-worker", "/fail"),
        health.heartbeat_url("KEY", "notification-worker"),
    ]

    sent.clear()
    task = asyncio.create_task(
        health.heartbeat_loop(None, "notification-worker", check_db=check_db, interval_s=0.001)
    )
    await asyncio.sleep(0.05)
    task.cancel()
    assert sent == []


async def test_a_busy_probe_port_is_logged_and_does_not_stop_the_worker() -> None:
    busy = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    busy.bind(("127.0.0.1", 0))
    busy.listen(1)
    port = busy.getsockname()[1]
    try:
        runner = await health.start_probes(port)
    finally:
        busy.close()
    assert runner is None


async def test_aiohttp_error_keeps_the_request_context() -> None:
    import structlog
    from aiohttp import web
    from aiohttp.test_utils import make_mocked_request

    structlog.contextvars.clear_contextvars()

    async def boom(request: web.Request) -> web.StreamResponse:
        raise RuntimeError("boom")

    request = make_mocked_request("GET", "/x", headers={"X-Request-ID": "r1"})
    with pytest.raises(RuntimeError, match="boom"):
        await aiohttp_log_context(request, boom)
    assert structlog.contextvars.get_contextvars()["request_id"] == "r1"
    structlog.contextvars.clear_contextvars()


def test_key_alone_builds_the_standard_check_url() -> None:
    from tezmath_notification.shared.config import Settings

    slug = Settings.model_fields["hc_slug"].default
    assert slug == "bot-tezmath-notification"
    assert (
        health.heartbeat_url("KEY", slug)
        == "https://hc-ping.com/KEY/bot-tezmath-notification?create=1"
    )


async def test_a_ping_error_of_any_kind_is_swallowed_so_the_loop_goes_on(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def boom(*_args: object, **_kwargs: object) -> None:
        raise RuntimeError("not an aiohttp error")

    monkeypatch.setattr(health.aiohttp, "ClientSession", boom)
    await health._send_ping("https://hc-ping.com/KEY/x?create=1")
