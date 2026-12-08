from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from tezmath_renderer.presentation.api.render import router
from tezmath_renderer.shared import observability
from tezmath_renderer.shared.config import get_settings


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    # The renderer has no database; ready means startup completed (0008.22: no external call here).
    observability.mark_ready()
    yield
    observability.mark_not_ready()


observability.configure_logging()
observability.init_sentry(get_settings().sentry_dsn)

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


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/ready")
async def ready() -> Response:
    if observability.is_ready():
        return JSONResponse({"status": "ready"})
    return JSONResponse({"status": "not ready"}, status_code=503)


@app.get("/metrics")
async def metrics() -> Response:
    return Response(generate_latest(observability.registry), media_type=CONTENT_TYPE_LATEST)
