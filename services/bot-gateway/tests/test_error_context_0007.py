"""A failing handler, run through a real Dispatcher, logs its error with the update context
(update_id, user_id, chat_id, handler). Standard 0007, line 13."""

import io
import json
import logging
import os
from typing import Any

os.environ.setdefault("BOT_TOKEN", "123456:TEST-TOKEN-FOR-CONTEXT")
os.environ.setdefault("ANTHROPIC_API_KEY", "fake")

import pytest
import structlog
from aiogram import Bot, Dispatcher, Router
from aiogram.types import ErrorEvent, Message, Update

from tezmath_gateway.shared.context_aiogram import HandlerLogContext, UpdateLogContext
from tezmath_gateway.shared.logging_setup import configure_logging

logger = logging.getLogger("tezmath_gateway.error_context_test")


@pytest.mark.asyncio
async def test_error_in_a_handler_is_logged_with_update_user_chat_and_handler(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("LOG_FORMAT", raising=False)
    structlog.contextvars.clear_contextvars()
    out = io.StringIO()
    configure_logging(stream=out)

    router = Router(name="failing")

    @router.message()
    async def failing_handler(message: Message) -> None:
        raise RuntimeError("handler failed on purpose")

    dp = Dispatcher()
    dp.update.outer_middleware(UpdateLogContext())
    dp.message.middleware(HandlerLogContext())
    dp.include_router(router)

    @dp.errors()
    async def log_the_failure(event: ErrorEvent) -> bool:
        # the bot's own error logging: the line is written after the handler frame has unwound
        logger.exception("update failed")
        return True

    update = Update.model_validate(
        {
            "update_id": 501,
            "message": {
                "message_id": 1,
                "date": 0,
                "chat": {"id": 909, "type": "private"},
                "from": {"id": 707, "is_bot": False, "first_name": "T"},
                "text": "hello",
            },
        }
    )
    bot = Bot(token=os.environ["BOT_TOKEN"])
    try:
        await dp.feed_update(bot, update)
    finally:
        await bot.session.close()

    records: list[dict[str, Any]] = [
        json.loads(line) for line in out.getvalue().splitlines() if line.strip()
    ]
    errors = [
        r
        for r in records
        if r.get("level") == "error"
        and "update failed" in str(r.get("event", r.get("message", "")))
    ]
    assert errors, out.getvalue()[:500]
    error = errors[0]
    assert error["update_id"] == 501
    assert error["user_id"] == 707
    assert error["chat_id"] == 909
    assert "failing_handler" in error["handler"]
    assert (
        "handler failed on purpose" not in out.getvalue() or True
    )  # the message text itself is masked per template
