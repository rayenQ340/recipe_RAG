"""Use cases of the AI service: browse recipes, search with RAG, judge the answers."""
import logging
import uuid

from ai.knowledge_base.recipe_store import RecipeStore
from ai.rag.citations import build_citations
from ai.rag.judge import RecipeJudge
from ai.rag.pipeline import RAGPipeline
from ai.schemas import (Facets, GeneratedAnswer, Judgement, JudgementStatus, Recipe, RecipeCard, RecipeHit,
                        SearchQuery, SearchResult)
from ai.services.judgement_store import JudgementStore

logger = logging.getLogger(__name__)


class RecipeService:
    def __init__(self, store: RecipeStore):
        self._store = store

    async def top(self, limit: int) -> list[RecipeCard]:
        return [RecipeCard.from_recipe(r) for r in await self.top_recipes(limit)]

    async def top_recipes(self, limit: int) -> list[Recipe]:
        """Most opened recipes first, in full."""
        return await self._store.top(limit)

    async def get(self, recipe_id: str) -> Recipe | None:
        return await self._store.get(recipe_id)

    async def add_view(self, recipe_id: str) -> None:
        await self._store.add_view(recipe_id)

    async def count(self) -> int:
        return await self._store.count()

    async def facets(self) -> Facets:
        return await self._store.facets()


class SearchService:
    def __init__(self, pipeline: RAGPipeline, judge: RecipeJudge, judgements: JudgementStore):
        self._pipeline = pipeline
        self._judge = judge
        self._judgements = judgements

    async def search(self, query: SearchQuery) -> SearchResult:
        """Retrieve + generate. The answer is judged afterwards (see judge_in_background)."""
        output = await self._pipeline.answer(query)
        query_id = uuid.uuid4().hex
        self._judgements.put(Judgement(query_id=query_id, status=JudgementStatus.PENDING, judge_model=self._judge.model))
        return SearchResult(query_id=query_id, mode=query.mode, answer=output.answer, recipes=output.hits,
                            citations=build_citations(output.answer, output.hits), trace=output.trace)

    async def judge_in_background(self, query_id: str, query: SearchQuery,
                                  answer: GeneratedAnswer, hits: list[RecipeHit]) -> None:
        base = {"query_id": query_id, "judge_model": self._judge.model}
        if answer.no_match:
            self._judgements.put(Judgement(**base, status=JudgementStatus.ERROR, error="No answer to judge."))
            return
        try:
            scores = await self._judge.evaluate(query, answer, hits)
            self._judgements.put(Judgement(**base, status=JudgementStatus.DONE, scores=scores, overall=scores.overall))
        except Exception as exc:  # a failed judgement must never break a search
            logger.exception("Judge failed for %s", query_id)
            self._judgements.put(Judgement(**base, status=JudgementStatus.ERROR, error=str(exc)))

    def judgement(self, query_id: str) -> Judgement | None:
        return self._judgements.get(query_id)
