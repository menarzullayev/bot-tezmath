"""Logging template (decisions 0008.75-0008.80): JSON, masking, context, LOG_LEVEL fallback."""

import asyncio
import io
import json
import logging
from collections.abc import MutableMapping
from typing import Any

import pytest
import structlog

from tezmath_renderer.shared.context_aiohttp import aiohttp_log_context
from tezmath_renderer.shared.context_asgi import RequestLogContext
from tezmath_renderer.shared.logging_setup import MASK, configure_logging

# Built at run time so no token-shaped literal sits in the source (secret scanners).
FAKE_BOT_TOKEN = "12345678" + ":" + "fake" * 9
FAKE_SECRET = "not-a-real-secret-" + "value"


@pytest.fixture
def buf(monkeypatch: pytest.MonkeyPatch) -> io.StringIO:
    monkeypatch.delenv("LOG_FORMAT", raising=False)
    structlog.contextvars.clear_contextvars()
    out = io.StringIO()
    configure_logging(stream=out)
    return out


def lines(out: io.StringIO) -> list[dict[str, Any]]:
    return [json.loads(line) for line in out.getvalue().splitlines() if line.strip()]


def test_structlog_line_is_json_with_required_keys(buf: io.StringIO) -> None:
    structlog.get_logger("app").info("started", workers=2)
    (line,) = lines(buf)
    assert line["event"] == "started"
    assert line["level"] == "info"
    assert line["logger"] == "app"
    assert line["workers"] == 2
    assert line["timestamp"].endswith("Z")


def test_stdlib_line_goes_through_the_same_chain(buf: io.StringIO) -> None:
    logging.getLogger("aiogram.dispatcher").warning(
        "polling %s", "stopped", extra={"api_key": FAKE_SECRET}
    )
    (line,) = lines(buf)
    assert line["event"] == "polling stopped"
    assert line["level"] == "warning"
    assert line["api_key"] == MASK


def test_secret_keys_and_bot_tokens_are_masked(buf: io.StringIO) -> None:
    log = structlog.get_logger("app")
    log.info(
        f"connecting with {FAKE_BOT_TOKEN}",
        token=FAKE_SECRET,
        db={"dsn": FAKE_SECRET, "host": "db"},
        headers=[{"Authorization": FAKE_SECRET}],
        init_data=FAKE_SECRET,
        phone_number=FAKE_SECRET,
        url=f"https://api.telegram.org/bot{FAKE_BOT_TOKEN}/getMe",
        user_id=42,
    )
    raw = buf.getvalue()
    assert FAKE_SECRET not in raw
    assert FAKE_BOT_TOKEN not in raw
    (line,) = lines(buf)
    assert line["token"] == MASK
    assert line["db"] == {"dsn": MASK, "host": "db"}
    assert line["user_id"] == 42  # numeric ids are not secrets (0008.76)


def test_exception_text_is_masked(buf: io.StringIO) -> None:
    try:
        raise RuntimeError(f"bad token {FAKE_BOT_TOKEN}")
    except RuntimeError:
        logging.getLogger("app").exception("send failed")
    assert FAKE_BOT_TOKEN not in buf.getvalue()
    assert "RuntimeError" in lines(buf)[0]["exception"]


def test_bound_context_is_on_structlog_and_stdlib_lines(buf: io.StringIO) -> None:
    structlog.contextvars.bind_contextvars(update_id=7, user_id=8, chat_id=9)
    structlog.get_logger("app").info("a")
    logging.getLogger("lib").info("b")
    for line in lines(buf):
        assert (line["update_id"], line["user_id"], line["chat_id"]) == (7, 8, 9)
    structlog.contextvars.clear_contextvars()


def test_console_format_only_on_request(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LOG_FORMAT", "console")
    out = io.StringIO()
    configure_logging(stream=out)
    structlog.get_logger("app").info("hello", token=FAKE_SECRET)
    text = out.getvalue()
    assert "hello" in text
    assert FAKE_SECRET not in text
    with pytest.raises(json.JSONDecodeError):
        json.loads(text.splitlines()[0])


def test_unknown_log_format_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LOG_FORMAT", "xml")
    with pytest.raises(ValueError, match="LOG_FORMAT"):
        configure_logging(stream=io.StringIO())


def test_known_log_level_is_applied() -> None:
    configure_logging("debug", stream=io.StringIO())
    assert logging.getLogger().level == logging.DEBUG


def test_unknown_log_level_falls_back_to_info_with_one_warning() -> None:
    out = io.StringIO()
    configure_logging("verbose", stream=out)
    assert logging.getLogger().level == logging.INFO
    warned = [line for line in lines(out) if line["event"] == "log_level_invalid"]
    assert len(warned) == 1
    assert warned[0]["given"] == "verbose"
    assert warned[0]["level"] == "warning"


def test_asgi_middleware_binds_request_id() -> None:
    asyncio.run(_test_asgi_middleware_binds_request_id_body())


async def _test_asgi_middleware_binds_request_id_body() -> None:
    seen: dict[str, Any] = {}
    sent: list[MutableMapping[str, Any]] = []

    async def app(_scope: Any, _receive: Any, send: Any) -> None:
        seen.update(structlog.contextvars.get_contextvars())
        await send({"type": "http.response.start", "status": 200, "headers": []})

    async def send(message: MutableMapping[str, Any]) -> None:
        sent.append(message)

    async def receive() -> dict[str, Any]:
        return {"type": "http.request"}

    scope = {
        "type": "http",
        "method": "GET",
        "path": "/health",
        "headers": [(b"x-request-id", b"abc-1")],
    }
    await RequestLogContext(app)(scope, receive, send)
    assert (seen["request_id"], seen["method"], seen["path"]) == ("abc-1", "GET", "/health")
    assert (b"x-request-id", b"abc-1") in sent[0]["headers"]

    scope["headers"] = [(b"x-request-id", b"bad id; drop table")]
    await RequestLogContext(app)(scope, receive, send)
    assert seen["request_id"] != "bad id; drop table"
    assert len(seen["request_id"]) == 32


def test_aiohttp_middleware_binds_request_id() -> None:
    asyncio.run(_test_aiohttp_middleware_binds_request_id_body())


async def _test_aiohttp_middleware_binds_request_id_body() -> None:
    from aiohttp import web
    from aiohttp.test_utils import make_mocked_request

    seen: dict[str, Any] = {}

    async def handler(_request: web.Request) -> web.Response:
        seen.update(structlog.contextvars.get_contextvars())
        return web.Response(text="ok")

    request = make_mocked_request("POST", "/webhook?x=1", headers={"X-Request-ID": "r-9"})
    response = await aiohttp_log_context(request, handler)
    assert (seen["request_id"], seen["method"], seen["path"]) == ("r-9", "POST", "/webhook")
    assert response.headers["X-Request-ID"] == "r-9"
    assert structlog.contextvars.get_contextvars() == {}
