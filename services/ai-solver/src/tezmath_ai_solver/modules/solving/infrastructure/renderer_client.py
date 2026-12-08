import logging

import aiohttp

from tezmath_ai_solver.shared.config import get_settings

settings = get_settings()
logger = logging.getLogger(__name__)


async def render_latex(latex_source: str) -> str | None:
    try:
        timeout = aiohttp.ClientTimeout(total=None, connect=30, sock_read=30)
        async with (
            aiohttp.ClientSession(timeout=timeout, trust_env=True) as client,
            client.post(
                f"{settings.renderer_url}/render",
                json={"latex": latex_source},
                allow_redirects=False,
            ) as resp,
        ):
            if not 200 <= resp.status < 300:
                raise RuntimeError(f"HTTP {resp.status}")
            data = await resp.json(content_type=None)
            url: str | None = data.get("url")
            return url
    except Exception as e:
        logger.warning(f"Renderer error: {e}")
        return None
