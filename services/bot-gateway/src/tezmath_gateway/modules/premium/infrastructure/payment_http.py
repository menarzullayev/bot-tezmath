import json
import logging
from typing import Any

import aiohttp

from tezmath_gateway.shared.config import get_settings

logger = logging.getLogger(__name__)

PAYMENT_SERVICE_URL = "http://payment:8002"


class PaymentHttpGateway:
    """Service-to-service call to the payment service inside the compose network."""

    async def create_order(
        self, *, user_id: int, method: str, amount: int, period: str
    ) -> dict[str, Any] | None:
        settings = get_settings()
        try:
            timeout = aiohttp.ClientTimeout(total=None, connect=10, sock_read=10)
            async with (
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
                result: dict[str, Any] = json.loads(body)
                return result
        except Exception as e:
            logger.error(f"Payment service error: {e}")
            return None
