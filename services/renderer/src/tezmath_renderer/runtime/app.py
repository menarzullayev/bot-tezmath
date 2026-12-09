from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response

from tezmath_renderer.presentation.api.render import router
from tezmath_renderer.runtime import probes
from tezmath_renderer.shared import observability
from tezmath_renderer.shared.config import get_settings
from tezmath_renderer.shared.context_asgi import RequestLogContext


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    # Probes on loopback in the uvicorn loop; ready once startup completes (no database here).
    runner = await probes.serve(get_settings().probe_port)
    observability.mark_ready()
    yield
    observability.mark_not_ready()
    await runner.cleanup()


observability.configure_logging()
observability.init_sentry(get_settings().sentry_dsn)

app = FastAPI(title="TezMath Renderer", version="1.0.0", lifespan=lifespan)
app.add_middleware(RequestLogContext)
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
