from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from admin_panel.presentation.api import analytics, auth, broadcast, payments, users
from admin_panel.shared import observability
from admin_panel.shared.config import ObservabilitySettings

observability.configure_logging()
observability.init_sentry(ObservabilitySettings().sentry_dsn)

app = FastAPI(title="TezMath Admin Panel", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router, prefix="/api/v1/auth", tags=["auth"])
app.include_router(users.router, prefix="/api/v1/users", tags=["users"])
app.include_router(analytics.router, prefix="/api/v1/analytics", tags=["analytics"])
app.include_router(payments.router, prefix="/api/v1/payments", tags=["payments"])
app.include_router(broadcast.router, prefix="/api/v1/broadcast", tags=["broadcast"])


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
