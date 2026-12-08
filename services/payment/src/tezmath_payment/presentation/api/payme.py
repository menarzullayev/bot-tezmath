import logging
from typing import Any

from fastapi import APIRouter, HTTPException, Request

from tezmath_payment.modules.payme.application.use_cases import UnknownPaymeMethodError, dispatch
from tezmath_payment.modules.payme.domain.rpc import (
    INTERNAL_ERROR,
    METHOD_NOT_FOUND,
    basic_password_matches,
)
from tezmath_payment.modules.payme.infrastructure.repository import PaymeRepository
from tezmath_payment.shared.config import get_settings
from tezmath_payment.shared.db import get_engine

router = APIRouter()
logger = logging.getLogger(__name__)


@router.post("")
async def payme_handler(request: Request) -> dict[str, Any]:
    if not basic_password_matches(
        request.headers.get("Authorization", ""), get_settings().payme_secret_key
    ):
        raise HTTPException(status_code=401, detail="Unauthorized")

    body = await request.json()
    method = body.get("method")
    params = body.get("params", {})
    rpc_id = body.get("id")

    try:
        result = await dispatch(PaymeRepository(await get_engine()), method, params)
    except UnknownPaymeMethodError:
        return {
            "jsonrpc": "2.0",
            "id": rpc_id,
            "error": {"code": METHOD_NOT_FOUND, "message": "Method not found"},
        }
    except Exception as e:
        logger.error(f"Payme handler error: {e}")
        return {
            "jsonrpc": "2.0",
            "id": rpc_id,
            "error": {"code": INTERNAL_ERROR, "message": str(e)},
        }
    return {"jsonrpc": "2.0", "id": rpc_id, "result": result}
