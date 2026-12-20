"""Semantic retriever: recipes whose meaning is close to the request ('creamy fish stew')."""
from ai.knowledge_base.recipe_store import RecipeStore
from ai.rag.embeddings import Embedder
from ai.rag.retrievers.candidate import Candidate
from ai.schemas import SearchQuery


class VectorRetriever:
    def __init__(self, store: RecipeStore, embedder: Embedder):
        self._store = store
        self._embedder = embedder

    async def search(self, query: SearchQuery, k: int) -> list[Candidate]:
        vector = await self._embedder.embed_query(query.as_text())
        return [Candidate(rid, score) for rid, score in await self._store.vector_search(vector, limit=k, filters=query.filters)]
