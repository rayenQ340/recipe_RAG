"""User accounts in MongoDB. UserRepository is the interface; tests use an in-memory version of it."""
from datetime import datetime, timezone
from typing import Protocol

from bson import ObjectId
from bson.errors import InvalidId
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import DuplicateKeyError

from app.db.mongo import USERS


class EmailAlreadyUsedError(Exception):
    pass


class UserRepository(Protocol):
    async def create(self, name: str, email: str, password_hash: str) -> dict: ...
    async def get_by_email(self, email: str) -> dict | None: ...
    async def get_by_id(self, user_id: str) -> dict | None: ...


class MongoUserRepository:
    def __init__(self, db: AsyncDatabase):
        self._users = db[USERS]

    async def create(self, name: str, email: str, password_hash: str) -> dict:
        doc = {"name": name, "email": email.lower(), "password_hash": password_hash,
               "created_at": datetime.now(timezone.utc)}
        try:
            result = await self._users.insert_one(doc)
        except DuplicateKeyError as exc:
            raise EmailAlreadyUsedError(email) from exc
        return {**doc, "_id": result.inserted_id}

    async def get_by_email(self, email: str) -> dict | None:
        return await self._users.find_one({"email": email.lower()})

    async def get_by_id(self, user_id: str) -> dict | None:
        try:
            return await self._users.find_one({"_id": ObjectId(user_id)})
        except InvalidId:
            return None
