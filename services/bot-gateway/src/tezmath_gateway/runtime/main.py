import asyncio
import logging

from aiogram import Bot, Dispatcher

from tezmath_gateway.runtime import probes
from tezmath_gateway.runtime.app import build_bot, build_dispatcher
from tezmath_gateway.runtime.readiness import pulse_and_check
from tezmath_gateway.runtime.webhook import run_webhook
from tezmath_gateway.runtime.wiring import build_container
from tezmath_gateway.shared import observability
from tezmath_gateway.shared.config import Settings, get_settings
from tezmath_gateway.shared.logging_setup import configure_logging

logger = logging.getLogger(__name__)


async def _run(bot: Bot, dp: Dispatcher, settings: Settings) -> None:
    runner = await probes.start_probes(settings.probe_port)
    heartbeat = asyncio.create_task(
        probes.heartbeat_loop(
            settings.hc_ping_key or None,
            settings.hc_slug,
            check_db=lambda: pulse_and_check(bot),
        )
    )
    try:
        if settings.environment == "production":
            await run_webhook(bot, dp, settings)
        else:
            logger.info("Polling mode aktiv")
            await dp.start_polling(bot, drop_pending_updates=True)
    finally:
        # shutdown: the heartbeat stops first, then the probes, then the Telegram session closes,
        # also when polling or the webhook raised
        await probes.stop_heartbeat(heartbeat)
        if runner is not None:
            await runner.cleanup()
        await bot.session.close()


def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    observability.init_sentry(
        settings.sentry_dsn,
        secrets=(
            settings.bot_token,
            settings.anthropic_api_key,
            settings.webhook_secret,
            settings.database_url,
            settings.internal_api_key,
        ),
    )
    logger.info(f"Starting TezMathRobot [{settings.environment}]")

    bot = build_bot(settings.bot_token)
    dp = build_dispatcher(build_container(bot))
    asyncio.run(_run(bot, dp, settings))


if __name__ == "__main__":
    main()
