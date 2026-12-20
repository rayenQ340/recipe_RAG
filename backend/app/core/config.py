"""Backend settings, read from backend/.env."""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", extra="ignore")

    # MongoDB: user accounts only
    mongo_uri: str = "mongodb://localhost:27017/?directConnection=true"
    mongo_db: str = "recipe_rag"

    # Auth (JWT in an httpOnly cookie)
    jwt_secret: str = "change-me"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60 * 24
    cookie_name: str = "access_token"
    cookie_secure: bool = False  # True behind HTTPS

    # The AI service (recipes, RAG search, judge)
    ai_service_url: str = "http://localhost:8001"
    ai_timeout_s: float = 120.0  # a search can take a while (retrieval + LLM)


@lru_cache
def get_settings() -> Settings:
    return Settings()
