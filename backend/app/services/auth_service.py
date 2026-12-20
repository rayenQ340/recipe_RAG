from app.core.config import Settings
from app.core.security import create_access_token, hash_password, verify_password
from app.repositories.user_repository import UserRepository
from app.schemas.user import LoginRequest, RegisterRequest, UserPublic


class InvalidCredentialsError(Exception):
    pass


def _to_public(user: dict) -> UserPublic:
    return UserPublic(id=str(user["_id"]), name=user["name"], email=user["email"])


class AuthService:
    def __init__(self, users: UserRepository, settings: Settings):
        self._users = users
        self._settings = settings

    async def register(self, data: RegisterRequest) -> UserPublic:
        return _to_public(await self._users.create(data.name, data.email, hash_password(data.password)))

    async def login(self, data: LoginRequest) -> tuple[UserPublic, str]:
        """The user and a fresh JWT."""
        user = await self._users.get_by_email(data.email)
        if user is None or not verify_password(data.password, user["password_hash"]):
            raise InvalidCredentialsError()
        return _to_public(user), create_access_token(str(user["_id"]), self._settings)

    async def get_user(self, user_id: str) -> UserPublic | None:
        user = await self._users.get_by_id(user_id)
        return _to_public(user) if user else None
