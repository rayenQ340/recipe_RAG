"""An in-memory user store with the same interface as MongoUserRepository (no MongoDB needed in tests)."""
import itertools

from app.repositories.user_repository import EmailAlreadyUsedError


class InMemoryUserRepository:
    def __init__(self):
        self._users: dict[str, dict] = {}
        self._ids = itertools.count(1)

    async def create(self, name: str, email: str, password_hash: str) -> dict:
        if any(u["email"] == email.lower() for u in self._users.values()):
            raise EmailAlreadyUsedError(email)
        user = {"_id": f"{next(self._ids):024x}", "name": name, "email": email.lower(), "password_hash": password_hash}
        self._users[user["_id"]] = user
        return user

    async def get_by_email(self, email: str) -> dict | None:
        return next((u for u in self._users.values() if u["email"] == email.lower()), None)

    async def get_by_id(self, user_id: str) -> dict | None:
        return self._users.get(user_id)
