"""
Qdrant setup: clients, the recipes collection, and how a recipe becomes a Qdrant point.

Each recipe is ONE point:
  id       deterministic UUID made from the recipe id (Qdrant ids must be integers or UUIDs)
  vector   embedding of "title + ingredients + description"
  payload  the full recipe (title, ingredients, steps, views...)
"""
import uuid

from qdrant_client import AsyncQdrantClient, QdrantClient
from qdrant_client.models import Distance, PayloadSchemaType, PointStruct, VectorParams

from ai.config import Settings
from ai.rag.ingredients import search_terms

_NAMESPACE = uuid.UUID("6f1c2b8e-5a4d-4c3b-9e2f-1a7d8c9b0e3f")  # same recipe id -> same point id
PAYLOAD_FIELDS = ("title", "description", "ingredients", "ingredients_normalized", "steps", "source",
                  # metadata (see metadata.py): citations and filters
                  "book", "chapter", "pages", "local_name", "category", "heat", "vegetarian", "servings", "time_minutes")
# Payload indexes: fast filters on the server (embedded Qdrant ignores them and filters by scanning).
FILTER_INDEXES = {"category": PayloadSchemaType.KEYWORD, "book": PayloadSchemaType.KEYWORD,
                  "vegetarian": PayloadSchemaType.BOOL, "heat": PayloadSchemaType.INTEGER,
                  "time_minutes": PayloadSchemaType.INTEGER}


def _client_args(settings: Settings) -> dict:
    """An http(s) URL -> Qdrant server. Anything else -> a local folder (embedded Qdrant, no server)."""
    if settings.qdrant_url.startswith(("http://", "https://")):
        return {"url": settings.qdrant_url, "api_key": settings.qdrant_api_key}
    return {"path": settings.qdrant_url}


def create_async_client(settings: Settings) -> AsyncQdrantClient:
    return AsyncQdrantClient(**_client_args(settings))


def create_sync_client(settings: Settings) -> QdrantClient:
    return QdrantClient(**_client_args(settings))


def point_id(recipe_id: str) -> str:
    return str(uuid.uuid5(_NAMESPACE, recipe_id))


def recipe_to_point(recipe: dict, vector: list[float]) -> PointStruct:
    """recipe: dict with "id" and the Recipe fields. Views start at 0."""
    payload = {"recipe_id": recipe["id"], **{k: recipe.get(k) for k in PAYLOAD_FIELDS if k in recipe}, "views": 0,
               "ingredient_terms": search_terms(recipe["ingredients_normalized"])}
    return PointStruct(id=point_id(recipe["id"]), vector=vector, payload=payload)


def ensure_collection(client: QdrantClient, settings: Settings, recreate: bool = False) -> None:
    name = settings.qdrant_collection
    if recreate and client.collection_exists(name):
        client.delete_collection(name)
    if client.collection_exists(name):
        return
    client.create_collection(
        collection_name=name,
        # Embeddings are L2-normalized, so cosine similarity is the right metric.
        vectors_config=VectorParams(size=settings.embedding_dim, distance=Distance.COSINE),
    )
    # Fast "recipes containing any of these ingredients" filters, and "most viewed first" ordering.
    client.create_payload_index(name, "ingredient_terms", field_schema=PayloadSchemaType.KEYWORD)
    client.create_payload_index(name, "views", field_schema=PayloadSchemaType.INTEGER)
    for field, schema in FILTER_INDEXES.items():
        client.create_payload_index(name, field, field_schema=schema)
