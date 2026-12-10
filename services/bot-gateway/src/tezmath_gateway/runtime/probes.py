"""Loopback probes and the Healthchecks heartbeat for the bot (0008.22, 0008.11c)."""

import asyncio
import contextlib
import logging
from collections.abc import Awaitable, Callable

import aiohttp
from aiohttp import web
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from tezmath_gateway.shared import observability
from tezmath_gateway.shared.context_aiohttp import aiohttp_log_context

logger = logging.getLogger(__name__)
HC_BASE = "https://hc-ping.com"
HEARTBEAT_INTERVAL_S = 60.0
PROBE_HOST = "127.0.0.1"  # loopback only: never reachable from outside the host (0008.22)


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
    try:
        # Loopback only: never reachable from outside the host (0008.22).
        await web.TCPSite(runner, PROBE_HOST, port).start()
    except OSError:
        await runner.cleanup()
        raise
    return runner


async def start_probes(port: int) -> web.AppRunner | None:
    """Loopback probes. A busy port is logged as an error; the worker goes on without them."""
    try:
        return await serve(port)
    except OSError as error:
        logger.error("probe server not started: port %s is busy (%s)", port, type(error).__name__)
        return None


def heartbeat_url(key: str, slug: str, suffix: str = "") -> str:
    # ?create=1 makes the check exist on first ping (0008.11); the schedule is set in the UI.
    return f"{HC_BASE}/{key}/{slug}{suffix}?create=1"


async def _send_ping(url: str) -> None:
    timeout = aiohttp.ClientTimeout(total=10)
    try:
        async with aiohttp.ClientSession(timeout=timeout) as session, session.get(url) as resp:
            if resp.status >= 400:
                logger.warning("heartbeat ping returned %s", resp.status)
    except Exception as error:  # any failure: the loop goes on; the URL holds the key, so type only
        logger.warning("heartbeat ping failed: %s", type(error).__name__)


async def heartbeat_loop(
    key: str | None,
    slug: str,
    *,
    check_db: Callable[[], Awaitable[bool]],
    interval_s: float | None = None,
) -> None:
    """Every minute: the live database check, then `ok` while it passes or `/fail` when not.

    Runs without a key too; the key only decides the pings (0008.11c).
    """
    interval = HEARTBEAT_INTERVAL_S if interval_s is None else interval_s
    if key:
        await _send_ping(heartbeat_url(key, slug, "/start"))
    while True:
        db_ok = await check_db()
        if key:
            await _send_ping(heartbeat_url(key, slug, "" if db_ok else "/fail"))
        await asyncio.sleep(interval)


async def stop_heartbeat(task: asyncio.Task[None]) -> None:
    """Cancel the heartbeat and wait until it has really stopped (a cancelled check must unwind)."""
    task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await task
