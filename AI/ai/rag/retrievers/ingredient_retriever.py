"""Keyword retriever for ingredient search: recipes sharing the most of the user's ingredients."""
from ai.knowledge_base.recipe_store import RecipeStore
from ai.rag.ingredients import normalize_list
from ai.rag.retrievers.candidate import Candidate
from ai.schemas import SearchQuery


class IngredientRetriever:
    def __init__(self, store: RecipeStore):
        self._store = store

    async def search(self, query: SearchQuery, k: int) -> list[Candidate]:
        ingredients = normalize_list(query.ingredients)
        if not ingredients:
            return []
        return [Candidate(rid, score) for rid, score in await self._store.ingredient_overlap_search(
            ingredients, limit=k, filters=query.filters)]
