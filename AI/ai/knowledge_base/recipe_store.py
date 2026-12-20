"""
Every read and write on the recipe knowledge base (Qdrant) used at runtime.

Search methods return (recipe_id, score) pairs, best first; the retrievers decide how to use them.
"""
import logging

from pydantic import ValidationError
from qdrant_client import AsyncQdrantClient
from qdrant_client.models import Direction, FieldCondition, Filter, MatchAny, OrderBy, Record, ScoredPoint

from ai.knowledge_base.qdrant_setup import point_id
from ai.rag.ingredients import compare_ingredients, ingredient_fit, search_terms
from ai.schemas import Recipe

logger = logging.getLogger(__name__)

MAX_INGREDIENT_SCAN = 2000  # recipes sharing an ingredient that are read, then ranked in Python
PAGE_SIZE = 1000


def _to_recipe(point: Record | ScoredPoint) -> Recipe | None:
    """None (plus a warning) for a point in an unexpected format, so one bad record can't break a search."""
    payload = dict(point.payload or {})
    try:
        return Recipe(id=payload.pop("recipe_id"), **payload)
    except (KeyError, ValidationError) as exc:
        logger.warning("Skipping malformed recipe point %s (re-run the ingest with --drop): %s", point.id, exc)
        return None


class RecipeStore:
    def __init__(self, client: AsyncQdrantClient, collection: str):
        self._client = client
        self._collection = collection

    # ---------------------------------------------------------------- reads
    async def get(self, recipe_id: str) -> Recipe | None:
        recipes = await self.get_many([recipe_id])
        return recipes[0] if recipes else None

    async def get_many(self, recipe_ids: list[str]) -> list[Recipe]:
        """Several recipes, in the order of recipe_ids (unknown ids are skipped)."""
        if not recipe_ids:
            return []
        points = await self._client.retrieve(self._collection, ids=[point_id(r) for r in recipe_ids], with_payload=True)
        by_id = {r.id: r for r in map(_to_recipe, points) if r is not None}
        return [by_id[rid] for rid in recipe_ids if rid in by_id]

    async def top(self, limit: int) -> list[Recipe]:
        """Most viewed recipes first."""
        points, _ = await self._client.scroll(
            self._collection, limit=limit, with_payload=True, with_vectors=False,
            order_by=OrderBy(key="views", direction=Direction.DESC),
        )
        return [r for r in map(_to_recipe, points) if r is not None]

    async def count(self) -> int:
        if not await self._client.collection_exists(self._collection):
            return 0
        return (await self._client.count(self._collection, exact=True)).count

    async def list_titles(self) -> list[tuple[str, str]]:
        """(recipe_id, title) of every recipe, for the fuzzy title search."""
        titles, offset = [], None
        while True:
            points, offset = await self._client.scroll(
                self._collection, limit=PAGE_SIZE, offset=offset,
                with_payload=["recipe_id", "title"], with_vectors=False,
            )
            titles += [(p.payload["recipe_id"], p.payload["title"]) for p in points]
            if offset is None:
                return titles

    # ---------------------------------------------------------------- writes
    async def add_view(self, recipe_id: str) -> None:
        recipe = await self.get(recipe_id)
        if recipe is not None:
            await self._client.set_payload(self._collection, payload={"views": recipe.views + 1},
                                           points=[point_id(recipe_id)])

    # ---------------------------------------------------------------- searches
    async def vector_search(self, query_vector: list[float], limit: int) -> list[tuple[str, float]]:
        """Semantic search: nearest recipe embeddings (cosine similarity)."""
        response = await self._client.query_points(
            self._collection, query=query_vector, limit=limit, with_payload=["recipe_id"],
        )
        return [(p.payload["recipe_id"], p.score) for p in response.points]

    async def ingredient_overlap_search(self, ingredients: list[str], limit: int) -> list[tuple[str, float]]:
        """
        Recipes sharing the most ingredients with the user's (normalized) list.
        1. Qdrant keeps the recipes having ANY word of them ("lentil" finds "brown lentil").
        2. They are ranked with the same matching as the matched/missing lists shown to the user:
           most matched ingredients first, then the highest share of the recipe the user can make.
        """
        points, _ = await self._client.scroll(
            self._collection,
            scroll_filter=Filter(must=[FieldCondition(key="ingredient_terms", match=MatchAny(any=search_terms(ingredients)))]),
            limit=MAX_INGREDIENT_SCAN, with_payload=["recipe_id", "ingredients_normalized"], with_vectors=False,
        )
        ranked = []
        for p in points:
            matched, missing = compare_ingredients(ingredients, p.payload["ingredients_normalized"])
            if matched:
                ranked.append((len(matched), ingredient_fit(ingredients, matched, missing), p.payload["recipe_id"]))
        ranked.sort(reverse=True)
        return [(recipe_id, score) for _matched, score, recipe_id in ranked[:limit]]
