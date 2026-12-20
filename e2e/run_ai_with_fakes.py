"""
Smoke-test launcher: the real AI service, with stand-in models (no Hugging Face download, no Groq calls)
and an embedded Qdrant filled by the real ingest. The MCP endpoint and the chef agent run for real. Usage, from the recipe-app folder:
    python e2e/run_ai_with_fakes.py      (listens on port 8001)
"""
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "AI"), str(ROOT / "AI" / "tests")]

import uvicorn  # noqa: E402
from fakes import FakeChefLLM, FakeEmbedder, FakeGeneratorLLM, FakeJudgeLLM, FakeReranker  # noqa: E402
from qdrant_client import AsyncQdrantClient  # noqa: E402

from ai.api.app import create_app  # noqa: E402
from ai.config import Settings  # noqa: E402
from ai.factory import build_components  # noqa: E402
from ai.ingestion.ingest import ingest, recipe_files  # noqa: E402

settings = Settings(_env_file=None, qdrant_url=tempfile.mkdtemp(prefix="qdrant_"), embedding_dim=64)
print("Ingested:", ingest(settings, recipe_files(settings, None), drop=True, embedder=FakeEmbedder()), "recipes")
components = build_components(settings, embedder=FakeEmbedder(), reranker=FakeReranker(),
                              generator_llm=FakeGeneratorLLM(), judge_llm=FakeJudgeLLM(), agent_llm=FakeChefLLM(),
                              qdrant=AsyncQdrantClient(path=settings.qdrant_url))
# The chef agent reaches the MCP tools over HTTP, at http://127.0.0.1:8001/mcp (the real transport).
uvicorn.run(create_app(components), port=8001, log_level="warning")
