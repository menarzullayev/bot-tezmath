import asyncio
import logging

from tezmath_gateway.runtime.app import build_bot, build_dispatcher
from tezmath_gateway.runtime.webhook import run_webhook
from tezmath_gateway.runtime.wiring import build_container
from tezmath_gateway.shared.config import get_settings
from tezmath_gateway.shared.logging_setup import configure_logging

logger = logging.getLogger(__name__)


def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    logger.info(f"Starting TezMathRobot [{settings.environment}]")

    bot = build_bot(settings.bot_token)
    dp = build_dispatcher(build_container(bot))

    if settings.environment == "production":
        asyncio.run(run_webhook(bot, dp, settings))
    else:
        logger.info("Polling mode aktiv")
        asyncio.run(dp.start_polling(bot, drop_pending_updates=True))


if __name__ == "__main__":
    main()
