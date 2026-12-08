"""Login and token use cases."""

import time

import jwt

from admin_panel.modules.auth.domain.errors import InvalidCredentialsError, InvalidTokenError
from admin_panel.modules.auth.domain.password import hash_password
from admin_panel.shared.config import get_auth_settings

TOKEN_TTL_SECONDS = 86400


def create_token(username: str) -> str:
    settings = get_auth_settings()
    payload = {
        "sub": username,
        "iat": int(time.time()),
        "exp": int(time.time()) + TOKEN_TTL_SECONDS,
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")


def login(username: str, password: str) -> str:
    settings = get_auth_settings()
    if username != "admin" or hash_password(password) != settings.admin_password_hash:
        raise InvalidCredentialsError(username)
    return create_token(username)


def verify_token(token: str) -> str:
    settings = get_auth_settings()
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])
    except jwt.PyJWTError as exc:
        raise InvalidTokenError(str(exc)) from exc
    return str(payload["sub"])
