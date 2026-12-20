import asyncio

from qdrant_client import AsyncQdrantClient
from qdrant_client.models import Distance, PointStruct, VectorParams

from ai.knowledge_base.qdrant_setup import point_id, recipe_to_point
from ai.knowledge_base.recipe_store import RecipeStore

RECIPES = [
    {"id": "a", "title": "A", "ingredients": ["eggs"], "ingredients_normalized": ["egg"], "steps": ["x"]},
    {"id": "b", "title": "B", "ingredients": ["feta"], "ingredients_normalized": ["feta"], "steps": ["y"]},
]


def run(test):
    async def wrapper():
        client = AsyncQdrantClient(location=":memory:")
        await client.create_collection("recipes", vectors_config=VectorParams(size=2, distance=Distance.COSINE))
        await client.upsert("recipes", points=[recipe_to_point(r, [1.0, float(i)]) for i, r in enumerate(RECIPES)])
        try:
            return await test(client, RecipeStore(client, "recipes"))
        finally:
            await client.close()
    return asyncio.run(wrapper())


def test_get_many_keeps_order_and_skips_unknown_ids():
    async def test(client, store):
        return [r.id for r in await store.get_many(["b", "missing", "a"])]
    assert run(test) == ["b", "a"]


def test_a_malformed_point_is_skipped_instead_of_crashing():
    async def test(client, store):
        await client.upsert("recipes", points=[PointStruct(id=point_id("old"), vector=[0.0, 1.0],
                                                           payload={"recipe_id": "old", "title": "Old format"})])
        return [r.id for r in await store.get_many(["old", "a"])]
    assert run(test) == ["a"]
