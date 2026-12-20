"""Keyword retriever for name search: typo-tolerant match on recipe titles."""
from ai.rag.retrievers.candidate import Candidate
from ai.rag.title_index import TitleIndex
from ai.schemas import SearchQuery


class TitleRetriever:
    def __init__(self, index: TitleIndex):
        self._index = index

    async def search(self, query: SearchQuery, k: int) -> list[Candidate]:
        return [Candidate(rid, score) for rid, score in await self._index.search(query.query, limit=k, filters=query.filters)]
