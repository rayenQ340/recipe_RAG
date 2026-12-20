"""
Backend: authentication + gateway between the website and the AI service.

Run from the backend folder:  uvicorn app.main:app --port 8000 --reload
"""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.api.routes import auth, chef, recipes
from app.core.config import get_settings
from app.db.mongo import create_client, ensure_indexes
from app.repositories.user_repository import MongoUserRepository, UserRepository
from app.services.ai_client import AIClient, AIServiceError

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def create_app(users: UserRepository | None = None, ai: AIClient | None = None) -> FastAPI:
    """`users` and `ai` let tests inject an in-memory user store and an in-process AI service."""
    settings = get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        mongo = None
        if users is None:
            mongo = create_client(settings)
            db = mongo[settings.mongo_db]
            await ensure_indexes(db)
            app.state.users = MongoUserRepository(db)
        else:
            app.state.users = users
        app.state.ai = ai or AIClient(settings.ai_service_url, settings.ai_timeout_s)
        yield
        await app.state.ai.close()
        if mongo is not None:
            await mongo.close()

    app = FastAPI(title="Recipe app backend", lifespan=lifespan)

    @app.exception_handler(AIServiceError)
    async def ai_error(request: Request, exc: AIServiceError):
        return JSONResponse(status_code=exc.status, content={"detail": exc.detail})

    # The Next.js app forwards /api/* here, so the browser sees a single origin: no CORS needed.
    app.include_router(auth.router, prefix="/api")
    app.include_router(recipes.router, prefix="/api")
    app.include_router(chef.router, prefix="/api")

    @app.get("/api/health", tags=["health"])
    async def health():
        try:
            ai_status = await app.state.ai.health()
        except AIServiceError as exc:
            ai_status = {"status": "down", "detail": exc.detail}
        return {"status": "ok", "ai": ai_status}

    return app


app = create_app()
