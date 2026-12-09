"""Loopback HTTP endpoints and Healthchecks heartbeat for the worker (0008.22, 0008.11)."""

import asyncio
import logging

import aiohttp
from aiohttp import web
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from tezmath_notification.shared import observability
from tezmath_notification.shared.context_aiohttp import aiohttp_log_context

logger = logging.getLogger(__name__)
HC_BASE = "https://hc-ping.com"
HEARTBEAT_INTERVAL_S = 60.0


async def _health(_: web.Request) -> web.Response:
    return web.json_response({"status": "ok"})


async def _ready(_: web.Request) -> web.Response:
    if observability.is_ready():
        return web.json_response({"status": "ready"})
    return web.json_response({"status": "not ready"}, status=503)


async def _metrics(_: web.Request) -> web.Response:
    return web.Response(
        body=generate_latest(observability.registry), content_type=CONTENT_TYPE_LATEST.split(";")[0]
    )


def build_app() -> web.Application:
    app = web.Application(middlewares=[aiohttp_log_context])
    app.router.add_get("/health", _health)
    app.router.add_get("/ready", _ready)
    app.router.add_get("/metrics", _metrics)
    return app


async def serve(port: int) -> web.AppRunner:
    runner = web.AppRunner(build_app())
    await runner.setup()
    # Loopback only: never reachable from outside the host (0008.22).
    await web.TCPSite(runner, "127.0.0.1", port).start()
    return runner


def heartbeat_url(key: str, slug: str, suffix: str = "") -> str:
    # ?create=1 makes the check exist on first ping (0008.11); the schedule is set in the UI.
    return f"{HC_BASE}/{key}/{slug}{suffix}?create=1"


async def heartbeat_loop(key: str, slug: str) -> None:
    url = heartbeat_url(key, slug)
    timeout = aiohttp.ClientTimeout(total=10)
    async with aiohttp.ClientSession(timeout=timeout) as session:
        while True:
            try:
                async with session.get(url) as resp:
                    if resp.status >= 400:
                        logger.warning("heartbeat ping returned %s", resp.status)
            except aiohttp.ClientError, TimeoutError:
                logger.warning("heartbeat ping failed")
            await asyncio.sleep(HEARTBEAT_INTERVAL_S)
