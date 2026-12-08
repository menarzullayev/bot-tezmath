import asyncio
import logging

from aiogram import Bot

from tezmath_gateway.runtime.app import build_bot, build_dispatcher
from tezmath_gateway.runtime.wiring import build_container
from tezmath_gateway.shared.config import Settings, get_settings
from tezmath_gateway.shared.logs import setup_logging

logger = logging.getLogger(__name__)


async def _run_webhook(bot: Bot, settings: Settings) -> None:
    # Parity with the previous PTB code: the webhook is registered, but no HTTP receiver is started
    # here. Flagged for the owner in the PR description; not changed in this refactor.
    await bot.set_webhook(
        url=f"{settings.webhook_url}/webhook", secret_token=settings.webhook_secret
    )
    logger.info("Webhook mode aktiv")
    await asyncio.Event().wait()


def main() -> None:
    settings = get_settings()
    setup_logging(settings.log_level)
    logger.info(f"Starting TezMathRobot [{settings.environment}]")

    bot = build_bot(settings.bot_token)
    dp = build_dispatcher(build_container(bot))

    if settings.environment == "production":
        asyncio.run(_run_webhook(bot, settings))
    else:
        logger.info("Polling mode aktiv")
        asyncio.run(dp.start_polling(bot, drop_pending_updates=True))


if __name__ == "__main__":
    main()
