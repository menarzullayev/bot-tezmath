"""A failing handler, run through the bot's own dispatcher, logs its error with the update context
(update_id, user_id, chat_id, handler). Standard 0007, line 13.

The dispatcher is the one the bot builds (runtime.app.build_dispatcher) with a real container; only
a failing router is added. The gateway has no error handler of its own, so the line that aiogram
writes is the one checked: if the bot loses its middleware, this test fails.
"""

import importlib
import io
import json
import os
from collections.abc import Iterator
from typing import Any

os.environ.setdefault("ANTHROPIC_API_KEY", "fake")

import pytest
import structlog
from aiogram import Bot, F, Router
from aiogram.types import CallbackQuery, Update

from tezmath_gateway.presentation.routers import callbacks, commands, messages, payments
from tezmath_gateway.runtime.app import build_dispatcher
from tezmath_gateway.runtime.wiring import build_container
from tezmath_gateway.shared.logging_setup import configure_logging

TOKEN = "123456:TEST-TOKEN-FOR-CONTEXT"


@pytest.fixture(autouse=True)
def _fresh_routers() -> Iterator[None]:
    # The routers are module-level objects, and aiogram lets a router belong to one dispatcher only.
    # Reloading the router modules before and after gives this test (and the next build in the
    # same run) new, unattached routers; the bot's build code is not changed.
    for module in (commands, messages, callbacks, payments):
        importlib.reload(module)
    yield
    for module in (commands, messages, callbacks, payments):
        importlib.reload(module)


@pytest.mark.asyncio
async def test_error_in_a_handler_is_logged_with_update_user_chat_and_handler(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Any
) -> None:
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'context.db'}")
    monkeypatch.delenv("LOG_FORMAT", raising=False)
    structlog.contextvars.clear_contextvars()
    out = io.StringIO()
    configure_logging(stream=out)

    bot = Bot(token=TOKEN)  # passed directly: CI sets BOT_TOKEN to a value aiogram refuses
    dp = build_dispatcher(build_container(bot))

    failing = Router(name="failing-for-the-context-test")

    @failing.callback_query(F.data == "context-test:fail")
    async def failing_handler(callback: CallbackQuery) -> None:
        raise RuntimeError("handler failed on purpose")

    dp.include_router(failing)

    update = Update.model_validate(
        {
            "update_id": 501,
            "callback_query": {
                "id": "cb-501",
                "from": {"id": 707, "is_bot": False, "first_name": "T"},
                "chat_instance": "ci",
                "data": "context-test:fail",
                "message": {
                    "message_id": 1,
                    "date": 0,
                    "chat": {"id": 909, "type": "private"},
                    "text": "menu",
                },
            },
        }
    )
    try:
        # the webhook path (the production mode): aiogram logs the exception with the update
        # context, then re-raises it to the server
        with pytest.raises(RuntimeError, match="handler failed on purpose"):
            await dp.feed_webhook_update(bot, update)
    finally:
        await bot.session.close()

    records: list[dict[str, Any]] = [
        json.loads(line) for line in out.getvalue().splitlines() if line.strip()
    ]
    errors = [r for r in records if r.get("level") == "error"]
    assert errors, out.getvalue()[:800]
    error = errors[0]
    assert error["update_id"] == 501
    assert error["user_id"] == 707
    assert error["chat_id"] == 909
    assert "failing_handler" in error["handler"]
    # the exception text stays on the stdout line for diagnosis; Sentry scrubs it separately
    assert "handler failed on purpose" in error["event"]
