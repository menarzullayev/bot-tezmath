import json
import logging

import aiohttp

from config import get_settings

settings = get_settings()
logger = logging.getLogger(__name__)

PAYMENT_SERVICE_URL = "http://payment:8002"


async def create_payment_order(
    *,
    user_id: int,
    method: str,
    amount: int,
    period: str,
) -> dict | None:
    try:
        timeout = aiohttp.ClientTimeout(total=None, connect=10, sock_read=10)
        async with (
            # service-to-service call inside the compose network
            aiohttp.ClientSession(timeout=timeout, trust_env=True) as client,
            client.post(
                f"{PAYMENT_SERVICE_URL}/api/v1/orders",
                json={"user_id": user_id, "method": method, "amount": amount, "period": period},
                headers={"X-Internal-Key": settings.internal_api_key},
                allow_redirects=False,
            ) as resp,
        ):
            if not 200 <= resp.status < 300:
                raise RuntimeError(f"HTTP {resp.status}")
            body = await resp.read()
            return json.loads(body)
    except Exception as e:
        logger.error(f"Payment service error: {e}")
        return None
