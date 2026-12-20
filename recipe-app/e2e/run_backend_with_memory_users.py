"""
Smoke-test launcher: the real backend, with users kept in memory instead of MongoDB.
It talks to the AI service on http://localhost:8001. Usage, from the recipe-app folder:
    python e2e/run_backend_with_memory_users.py      (listens on port 8000)
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "backend" / "tests")]

import uvicorn  # noqa: E402
from fakes import InMemoryUserRepository  # noqa: E402

from app.main import create_app  # noqa: E402

uvicorn.run(create_app(users=InMemoryUserRepository()), port=8000, log_level="warning")
