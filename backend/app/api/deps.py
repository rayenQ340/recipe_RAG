"""FastAPI dependencies: services and the current user."""
from fastapi import Depends, HTTPException, Request, status

from app.core.config import Settings, get_settings
from app.core.security import decode_access_token
from app.schemas.user import UserPublic
from app.services.ai_client import AIClient
from app.services.auth_service import AuthService


def get_auth_service(request: Request, settings: Settings = Depends(get_settings)) -> AuthService:
    return AuthService(request.app.state.users, settings)


def get_ai(request: Request) -> AIClient:
    return request.app.state.ai


async def get_current_user(request: Request, settings: Settings = Depends(get_settings),
                           auth: AuthService = Depends(get_auth_service)) -> UserPublic:
    """JWT from the httpOnly cookie (browser) or an Authorization: Bearer header (Swagger, scripts)."""
    token = request.cookies.get(settings.cookie_name)
    header = request.headers.get("Authorization", "")
    if not token and header.lower().startswith("bearer "):
        token = header[7:]
    user_id = decode_access_token(token, settings) if token else None
    user = await auth.get_user(user_id) if user_id else None
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")
    return user
