"""Webhook mode (0008.58): aiogram's aiohttp receiver on a public port, probes on loopback only."""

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
PROBE_HOST = "127.0.0.1"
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


def build_probe_app() -> web.Application:
    async def health(_: web.Request) -> web.Response:
        return web.json_response({"status": "ok"})

    app = web.Application(middlewares=[aiohttp_log_context])
    app.router.add_get("/health", health)
    return app


async def run_webhook(bot: Bot, dp: Dispatcher, settings: Settings) -> None:
    validate_webhook_secret(settings.webhook_secret)
    runners: list[web.AppRunner] = []
    try:
        for app, host, port in (
            (
                build_webhook_app(dp, bot, settings.webhook_secret),
                PUBLIC_HOST,
                settings.webhook_port,
            ),
            (build_probe_app(), PROBE_HOST, settings.probe_port),
        ):
            runner = web.AppRunner(app)
            await runner.setup()
            runners.append(runner)
            await web.TCPSite(runner, host, port).start()
            logger.info(f"listening on {host}:{port}")
        await bot.set_webhook(
            url=f"{settings.webhook_url}{WEBHOOK_PATH}", secret_token=settings.webhook_secret
        )
        logger.info("Webhook mode aktiv")
        await asyncio.Event().wait()
    finally:
        for runner in runners:
            await runner.cleanup()
