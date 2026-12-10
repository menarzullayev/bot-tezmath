"""App for the uvicorn child-process test: the real renderer app plus one route that raises."""

from tezmath_renderer.runtime.app import app


async def _raising_route() -> dict[str, str]:
    raise RuntimeError("route failed on purpose")


app.add_api_route("/_test/raise", _raising_route, methods=["GET"])
