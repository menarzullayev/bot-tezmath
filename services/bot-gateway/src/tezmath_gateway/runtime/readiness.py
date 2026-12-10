"""The bot's readiness for the heartbeat and /ready (decision 0008.11c)."""

import logging

from aiogram import Bot

from tezmath_gateway.shared import db, observability

logger = logging.getLogger(__name__)
# aiogram's default is 60 s: one slow round would hold the database check behind it
GETME_TIMEOUT_S = 10


async def pulse_and_check(bot: Bot) -> bool:
    """One minute: getMe (the Telegram timestamp), then the live database check.

    A quiet webhook bot makes no Telegram calls on its own, so the pulse is what keeps it ready.
    Ready only when both hold; a failed getMe leaves the timestamp stale, it does not raise.
    """
    try:
        await bot.get_me(request_timeout=GETME_TIMEOUT_S)
    except Exception as error:
        logger.warning("telegram pulse failed: %s", type(error).__name__)
    else:
        observability.mark_telegram_ok()
    return await db.check_live() and observability.telegram_healthy()
