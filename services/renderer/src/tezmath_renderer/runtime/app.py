import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response

from tezmath_renderer.modules.rendering.infrastructure import s3
from tezmath_renderer.presentation.api.render import router
from tezmath_renderer.runtime import probes
from tezmath_renderer.shared import observability
from tezmath_renderer.shared.config import get_settings
from tezmath_renderer.shared.context_asgi import RequestLogContext


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    # Probes and the heartbeat share uvicorn's loop; probes are on loopback only (0008.22).
    settings = get_settings()
    runner = await probes.start_probes(settings.probe_port)
    heartbeat = asyncio.create_task(
        probes.heartbeat_loop(
            settings.hc_ping_key or None, settings.hc_slug, check_db=s3.check_live
        )
    )
    yield
    await probes.stop_heartbeat(heartbeat)
    if runner is not None:
        await runner.cleanup()


observability.configure_logging()
observability.route_uvicorn_logs_through_root()
observability.init_sentry(get_settings().sentry_dsn, secrets=(get_settings().s3_secret_key,))

app = FastAPI(title="TezMath Renderer", version="1.0.0", lifespan=lifespan)
app.include_router(router)


@app.middleware("http")
async def count_requests(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    response = await call_next(request)
    route = request.scope.get("route")
    template = getattr(route, "path", "unmatched")  # low cardinality: route template, not URL
    observability.HTTP_REQUESTS.labels(
        route=template, status=f"{response.status_code // 100}xx"
    ).inc()
    return response


# Outermost on purpose: the context must be bound in the task the server logs errors from;
# a BaseHTTPMiddleware below runs the route in another task.
app.add_middleware(RequestLogContext)
