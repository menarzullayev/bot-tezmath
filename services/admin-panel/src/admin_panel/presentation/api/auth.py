from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from admin_panel.modules.auth.application import service
from admin_panel.modules.auth.domain.errors import InvalidCredentialsError

router = APIRouter()


class LoginRequest(BaseModel):
    username: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"  # noqa: S105  # OAuth2 token type name, not a secret


@router.post("/login", response_model=TokenResponse)
async def login(req: LoginRequest) -> TokenResponse:
    try:
        token = service.login(req.username, req.password)
    except InvalidCredentialsError:
        raise HTTPException(status_code=401, detail="Invalid credentials") from None
    return TokenResponse(access_token=token)
