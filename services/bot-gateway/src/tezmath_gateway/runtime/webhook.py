"""Webhook mode (0008.58): aiogram's aiohttp receiver on a public port; probes stay on loopback."""

import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.webhook.aiohttp_server import SimpleRequestHandler, setup_application
from aiohttp import web

from tezmath_gateway.shared.config import Settings
from tezmath_gateway.shared.context_aiohttp import aiohttp_log_context

logger = logging.getLogger(__name__)

WEBHOOK_PATH = "/webhook"
PUBLIC_HOST = "0.0.0.0"  # noqa: S104 public webhook listener by design (0008.58)
PLACEHOLDER_SECRETS = frozenset({"", "dev_secret"})


def validate_webhook_secret(secret: str) -> None:
    """Refuse to serve webhooks with the dev placeholder: anyone could post updates."""
    if secret in PLACEHOLDER_SECRETS:
        raise RuntimeError("WEBHOOK_SECRET is unset or the dev placeholder; set a real secret")


def build_webhook_app(dp: Dispatcher, bot: Bot, secret_token: str) -> web.Application:
    app = web.Application(middlewares=[aiohttp_log_context])
    # SimpleRequestHandler answers 401 unless X-Telegram-Bot-Api-Secret-Token matches.
    SimpleRequestHandler(dispatcher=dp, bot=bot, secret_token=secret_token).register(
        app, path=WEBHOOK_PATH
    )
    setup_application(app, dp, bot=bot)
    return app


async def run_webhook(bot: Bot, dp: Dispatcher, settings: Settings) -> None:
    validate_webhook_secret(settings.webhook_secret)
    runners: list[web.AppRunner] = []
    try:
        runner = web.AppRunner(build_webhook_app(dp, bot, settings.webhook_secret))
        await runner.setup()
        runners.append(runner)
        await web.TCPSite(runner, PUBLIC_HOST, settings.webhook_port).start()
        logger.info(f"listening on {PUBLIC_HOST}:{settings.webhook_port}")
        await bot.set_webhook(
            url=f"{settings.webhook_url}{WEBHOOK_PATH}", secret_token=settings.webhook_secret
        )
        logger.info("Webhook mode aktiv")
        await asyncio.Event().wait()
    finally:
        for runner in runners:
            await runner.cleanup()
