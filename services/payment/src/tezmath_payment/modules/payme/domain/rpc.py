"""Payme merchant API rules: Basic auth, JSON-RPC error codes and transaction states."""

import base64

METHOD_NOT_FOUND = -32601
ORDER_NOT_FOUND = -31050
TRANSACTION_NOT_FOUND = -31003
INTERNAL_ERROR = -31008

STATE_BY_STATUS = {"completed": 2, "cancelled": -1, "processing": 1}


def basic_password_matches(authorization: str, expected: str) -> bool:
    if not authorization.startswith("Basic "):
        return False
    try:
        decoded = base64.b64decode(authorization[6:]).decode()
        _, password = decoded.split(":", 1)
        return password == expected
    except Exception:
        return False


def state_for(status: str) -> int:
    return STATE_BY_STATUS.get(status, 1)
