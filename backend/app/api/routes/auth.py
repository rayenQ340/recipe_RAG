from fastapi import APIRouter, Depends, HTTPException, Response, status

from app.api.deps import get_auth_service, get_current_user
from app.core.config import Settings, get_settings
from app.repositories.user_repository import EmailAlreadyUsedError
from app.schemas.user import LoginRequest, RegisterRequest, UserPublic
from app.services.auth_service import AuthService, InvalidCredentialsError

router = APIRouter(prefix="/auth", tags=["auth"])


def _set_session_cookie(response: Response, token: str, settings: Settings) -> None:
    # httpOnly: JavaScript can't read the token, which protects it from XSS.
    response.set_cookie(settings.cookie_name, token, httponly=True, samesite="lax",
                        secure=settings.cookie_secure, max_age=settings.jwt_expire_minutes * 60)


@router.post("/register", response_model=UserPublic, status_code=status.HTTP_201_CREATED)
async def register(body: RegisterRequest, response: Response, auth: AuthService = Depends(get_auth_service),
                   settings: Settings = Depends(get_settings)):
    """Creates the account and logs the user in."""
    try:
        await auth.register(body)
    except EmailAlreadyUsedError:
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with this email already exists")
    user, token = await auth.login(LoginRequest(email=body.email, password=body.password))
    _set_session_cookie(response, token, settings)
    return user


@router.post("/login", response_model=UserPublic)
async def login(body: LoginRequest, response: Response, auth: AuthService = Depends(get_auth_service),
                settings: Settings = Depends(get_settings)):
    try:
        user, token = await auth.login(body)
    except InvalidCredentialsError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Wrong email or password")
    _set_session_cookie(response, token, settings)
    return user


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(response: Response, settings: Settings = Depends(get_settings)):
    response.delete_cookie(settings.cookie_name)


@router.get("/me", response_model=UserPublic)
async def me(user: UserPublic = Depends(get_current_user)):
    return user
