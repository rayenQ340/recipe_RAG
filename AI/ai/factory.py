"""Builds every component of the AI service from the settings: the only place that wires them together."""
from dataclasses import dataclass, field

from qdrant_client import AsyncQdrantClient

from ai.agent.chef import ChefAgent, SessionFactory
from ai.config import Settings
from ai.knowledge_base.qdrant_setup import create_async_client
from ai.knowledge_base.recipe_store import RecipeStore
from ai.rag.embeddings import Embedder
from ai.rag.generator import RecipeGenerator
from ai.rag.judge import RecipeJudge
from langchain_core.language_models import BaseChatModel

from ai.rag.llm import JSONLLM, make_chat_model
from ai.rag.pipeline import RAGPipeline
from ai.rag.reranker import Reranker
from ai.rag.retrievers.ingredient_retriever import IngredientRetriever
from ai.rag.retrievers.title_retriever import TitleRetriever
from ai.rag.retrievers.vector_retriever import VectorRetriever
from ai.rag.title_index import TitleIndex
from ai.services.judgement_store import JudgementStore
from ai.services.search_service import RecipeService, SearchService


@dataclass
class Components:
    recipes: RecipeService
    search: SearchService
    pipeline: RAGPipeline
    judge: RecipeJudge
    chef: ChefAgent
    qdrant: AsyncQdrantClient
    settings: Settings = field(repr=False, default=None)
    embedder: Embedder | None = field(repr=False, default=None)  # also used by the Ragas evaluation

    async def close(self) -> None:
        await self.qdrant.close()


def build_components(settings: Settings, embedder: Embedder | None = None, reranker: Reranker | None = None,
                     generator_llm: BaseChatModel | None = None, judge_llm: BaseChatModel | None = None,
                     qdrant: AsyncQdrantClient | None = None, agent_llm: BaseChatModel | None = None,
                     mcp_session: SessionFactory | None = None) -> Components:
    """
    The optional arguments let tests plug in stand-ins (no model download, no Groq calls).
    generator_llm / judge_llm / agent_llm: any LangChain chat model (ChatGroq in production, a fake in tests).
    mcp_session: opens a session with the MCP server (default: over HTTP, at settings.mcp_url).
    """
    qdrant = qdrant or create_async_client(settings)
    store = RecipeStore(qdrant, settings.qdrant_collection)
    embedder = embedder or Embedder(settings.embedding_model, settings.embedding_query_instruction)
    generator_llm = generator_llm or make_chat_model(settings.groq_generator_api_key, settings.generator_model,
                                                     temperature=0.2, reasoning_effort="low")
    judge_llm = judge_llm or make_chat_model(settings.groq_judge_api_key, settings.judge_model, temperature=0.0)

    pipeline = RAGPipeline(
        recipes=store,
        vector_retriever=VectorRetriever(store, embedder),
        title_retriever=TitleRetriever(TitleIndex(store)),
        ingredient_retriever=IngredientRetriever(store),
        reranker=reranker or Reranker(settings.reranker_model),
        generator=RecipeGenerator(JSONLLM(generator_llm)),
        candidate_k=settings.candidate_k,
        context_k=settings.context_k,
    )
    judge = RecipeJudge(JSONLLM(judge_llm))
    agent_llm = agent_llm or make_chat_model(settings.groq_generator_api_key, settings.agent_model,
                                             temperature=0.3, reasoning_effort="low")
    chef = ChefAgent(agent_llm, mcp_session or http_mcp_session(settings.mcp_url))
    return Components(recipes=RecipeService(store), search=SearchService(pipeline, judge, JudgementStore()),
                      pipeline=pipeline, judge=judge, chef=chef, qdrant=qdrant, settings=settings,
                      embedder=embedder)


def http_mcp_session(url: str) -> SessionFactory:
    """Sessions with an MCP server over Streamable HTTP (the chef agent is an MCP client)."""
    from langchain_mcp_adapters.client import MultiServerMCPClient
    client = MultiServerMCPClient({"recipes": {"transport": "streamable_http", "url": url}})
    return lambda: client.session("recipes")
