"""AI service settings, read from AI/.env."""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

AI_DIR = Path(__file__).resolve().parent.parent  # the AI folder
DATA_DIR = AI_DIR / "data"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=AI_DIR / ".env", extra="ignore")

    # --- Qdrant: the knowledge base (recipes + embeddings).
    # An http(s) URL for the Qdrant server, or a folder path to run Qdrant embedded (no server, handy for tests).
    qdrant_url: str = "http://localhost:6333"
    qdrant_api_key: str | None = None
    qdrant_collection: str = "recipes"

    # --- Groq: one key for the generator (also reads PDFs), one for the judge
    groq_generator_api_key: str = ""
    groq_judge_api_key: str = ""
    # Models your key can use: https://console.groq.com/docs/models
    generator_model: str = "openai/gpt-oss-120b"
    judge_model: str = "qwen/qwen3.8-27b"      # a different family than the generator
    extraction_model: str = "openai/gpt-oss-20b"

    # --- Ragas evaluation (judge key): the model Ragas uses to split claims and give verdicts
    ragas_model: str = "openai/gpt-oss-20b"

    # --- Chef assistant (tool-calling agent, generator key) and the MCP server it calls
    agent_model: str = "openai/gpt-oss-120b"     # must support tool calling on Groq
    mcp_url: str = "http://127.0.0.1:8001/mcp"   # this service's own MCP endpoint
    # Host headers accepted by the MCP endpoint (protection against DNS rebinding). "ai:*" is for Docker.
    mcp_allowed_hosts: list[str] = ["localhost", "localhost:*", "127.0.0.1", "127.0.0.1:*", "ai:*"]
    # Browser pages allowed to call it (requests without an Origin header, like the agent's, always pass):
    # the MCP Inspector's web UI.
    mcp_allowed_origins: list[str] = ["http://localhost:6274", "http://127.0.0.1:6274"]

    # --- Local models (downloaded once from Hugging Face, then cached)
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    embedding_dim: int = 384
    embedding_query_instruction: str = "Represent this sentence for searching relevant passages: "
    reranker_model: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"

    # --- Retrieval sizes
    candidate_k: int = 50  # candidates per retriever, before fusion and reranking
    context_k: int = 5     # recipes given to the generator

    # --- Data folders
    pdf_dir: Path = DATA_DIR / "pdfs"            # cookbook PDFs to extract
    recipes_dir: Path = DATA_DIR / "recipes"     # ready-made recipe JSON files
    extracted_dir: Path = DATA_DIR / "extracted"  # recipes extracted from the PDFs


@lru_cache
def get_settings() -> Settings:
    return Settings()
