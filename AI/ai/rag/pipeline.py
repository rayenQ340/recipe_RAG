"""
The RAG pipeline, step by step:

  1. Collect candidates   vector retriever  +  keyword retriever (fuzzy titles for names, overlap for ingredients)
  2. Fuse                 Reciprocal Rank Fusion -> one ranked list of ~50 candidates
  3. Load                 fetch the recipes, compute matched / missing ingredients
  4. Rerank               cross-encoder rescoring (config HYBRID_RERANK only)
  5. Ingredient fit       ingredient mode: blend relevance with "how much of it can I cook now"
  6. Generate             top-k recipes -> Groq generator -> grounded JSON answer

RetrievalConfig lets the evaluation scripts compare steps 1-5 with and without each component.
"""
import asyncio
from enum import Enum

from ai.schemas import GeneratedAnswer, RecipeHit, SearchMode, SearchQuery
from ai.rag.generator import RecipeGenerator
from ai.rag.ingredients import compare_ingredients, ingredient_fit, normalize_list
from ai.rag.reranker import Reranker
from ai.rag.retrievers.candidate import Candidate
from ai.rag.retrievers.fusion import reciprocal_rank_fusion
from ai.rag.retrievers.ingredient_retriever import IngredientRetriever
from ai.rag.retrievers.title_retriever import TitleRetriever
from ai.rag.retrievers.vector_retriever import VectorRetriever
from ai.knowledge_base.recipe_store import RecipeStore

INGREDIENT_FIT_WEIGHT = 0.4  # 0 = pure relevance, 1 = pure "can I cook it with what I have"


class RetrievalConfig(str, Enum):
    VECTOR_ONLY = "vector_only"        # semantic search alone (baseline)
    HYBRID = "hybrid"                  # semantic + keyword, fused with RRF
    HYBRID_RERANK = "hybrid_rerank"    # hybrid + cross-encoder reranking (production default)


class RAGPipeline:
    def __init__(
        self,
        recipes: RecipeStore,
        vector_retriever: VectorRetriever,
        title_retriever: TitleRetriever,
        ingredient_retriever: IngredientRetriever,
        reranker: Reranker,
        generator: RecipeGenerator,
        candidate_k: int,
        context_k: int,
    ):
        self._recipes = recipes
        self._vector = vector_retriever
        self._title = title_retriever
        self._ingredient = ingredient_retriever
        self._reranker = reranker
        self._generator = generator
        self._candidate_k = candidate_k
        self._context_k = context_k

    # ---------------------------------------------------------------- public API
    async def retrieve(self, query: SearchQuery, config: RetrievalConfig = RetrievalConfig.HYBRID_RERANK,
                       top_k: int | None = None) -> list[RecipeHit]:
        candidates = await self._collect_candidates(query, config)
        hits = await self._load_hits(candidates, query)
        if config is RetrievalConfig.HYBRID_RERANK:
            hits = await self._reranker.rerank(query.as_text(), hits)
        if query.mode is SearchMode.INGREDIENTS and config is not RetrievalConfig.VECTOR_ONLY:
            hits = _rank_by_ingredient_fit(hits, normalize_list(query.ingredients))
        return hits[: top_k or self._context_k]

    async def answer(self, query: SearchQuery, config: RetrievalConfig = RetrievalConfig.HYBRID_RERANK
                     ) -> tuple[GeneratedAnswer, list[RecipeHit]]:
        hits = await self.retrieve(query, config)
        answer = await self._generator.generate(query, hits)
        return answer, hits

    # ---------------------------------------------------------------- steps
    async def _collect_candidates(self, query: SearchQuery, config: RetrievalConfig) -> list[Candidate]:
        k = self._candidate_k
        if config is RetrievalConfig.VECTOR_ONLY:
            return await self._vector.search(query, k)

        keyword_retriever = self._title if query.mode is SearchMode.NAME else self._ingredient
        vector_ranking, keyword_ranking = await asyncio.gather(
            self._vector.search(query, k),
            keyword_retriever.search(query, k),
        )
        return reciprocal_rank_fusion([vector_ranking, keyword_ranking])[:k]

    async def _load_hits(self, candidates: list[Candidate], query: SearchQuery) -> list[RecipeHit]:
        scores = {c.recipe_id: c.score for c in candidates}
        recipes = await self._recipes.get_many(list(scores))
        user_ingredients = normalize_list(query.ingredients)

        hits = []
        for recipe in recipes:
            matched, missing = (compare_ingredients(user_ingredients, recipe.ingredients_normalized)
                                if user_ingredients else ([], []))
            hits.append(RecipeHit(**recipe.model_dump(), score=scores[recipe.id],
                                  matched_ingredients=matched, missing_ingredients=missing))
        return hits


def _rank_by_ingredient_fit(hits: list[RecipeHit], user: list[str]) -> list[RecipeHit]:
    """final = (1 - w) * relevance (min-max normalized) + w * ingredient fit."""
    if not hits:
        return hits
    low, high = min(h.score for h in hits), max(h.score for h in hits)
    spread = (high - low) or 1.0

    def blended(hit: RecipeHit) -> float:
        relevance = (hit.score - low) / spread
        fit = ingredient_fit(user, hit.matched_ingredients, hit.missing_ingredients)
        return (1 - INGREDIENT_FIT_WEIGHT) * relevance + INGREDIENT_FIT_WEIGHT * fit

    rescored = [hit.model_copy(update={"score": round(blended(hit), 4)}) for hit in hits]
    return sorted(rescored, key=lambda hit: hit.score, reverse=True)
