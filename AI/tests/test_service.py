"""
Integration test of the whole AI service:
real ingest of the shipped recipe files -> embedded Qdrant -> real pipeline -> HTTP API.
Only the models are stand-ins (see fakes.py).
"""
import pytest
from fakes import FakeEmbedder, FakeGeneratorLLM, FakeJudgeLLM, FakeReranker
from fastapi.testclient import TestClient
from qdrant_client import AsyncQdrantClient

from ai.api.app import create_app
from ai.config import Settings
from ai.factory import build_components
from ai.ingestion.ingest import ingest, recipe_files


@pytest.fixture(scope="module")
def settings(tmp_path_factory) -> Settings:
    path = tmp_path_factory.mktemp("qdrant")
    return Settings(_env_file=None, qdrant_url=str(path), embedding_dim=64)


@pytest.fixture(scope="module")
def client(settings):
    files = recipe_files(settings, None)
    total = ingest(settings, files, drop=True, embedder=FakeEmbedder())
    assert total == 31 + 51  # Tunisian Home Kitchen + Spicy Tunisian Food
    components = build_components(settings, embedder=FakeEmbedder(), reranker=FakeReranker(),
                                  generator_llm=FakeGeneratorLLM(), judge_llm=FakeJudgeLLM(),
                                  qdrant=AsyncQdrantClient(path=settings.qdrant_url))
    with TestClient(create_app(components)) as test_client:
        yield test_client


def test_health_counts_recipes(client):
    assert client.get("/health").json() == {"status": "ok", "recipes": 82}


def test_top_recipes_follow_views(client):
    first = client.get("/recipes/top").json()
    assert len(first) == 10 and {"id", "title", "ingredients_preview", "views"} <= set(first[0])
    for _ in range(3):
        assert client.post("/recipes/tn_021/views").status_code == 204
    client.post("/recipes/spicy_tunisian_food_011/views")
    top = client.get("/recipes/top?limit=3").json()
    assert [r["id"] for r in top[:2]] == ["tn_021", "spicy_tunisian_food_011"]
    assert top[0]["views"] == 3


def test_recipe_detail(client):
    recipe = client.get("/recipes/tn_021").json()
    assert recipe["title"].startswith("Date-Filled Semolina Diamonds") and len(recipe["steps"]) >= 5
    assert "date" in " ".join(recipe["ingredients_normalized"])
    assert client.get("/recipes/nope").status_code == 404


def test_name_search_survives_typos(client):
    result = client.post("/search", json={"mode": "name", "query": "makroud"}).json()
    ids = [r["id"] for r in result["recipes"]]
    assert "tn_021" in ids[:3]
    assert result["answer"]["source_recipe_ids"][0] in ids  # grounded in the retrieved recipes


def test_ingredient_search_reports_what_is_missing(client):
    result = client.post("/search", json={"mode": "ingredients",
                                          "ingredients": ["lentils", "onion", "harissa", "cumin"]}).json()
    top = result["recipes"][0]
    assert top["id"] == "spicy_tunisian_food_014"  # Spicy Lentil Soup
    assert "brown lentil" in top["matched_ingredients"]  # "lentils" matches "brown lentils"
    assert "carrot" in top["missing_ingredients"] and "water" not in top["missing_ingredients"]  # staples never missing


def test_judge_runs_after_the_answer(client):
    query_id = client.post("/search", json={"mode": "name", "query": "lablabi"}).json()["query_id"]
    judgement = client.get(f"/judgements/{query_id}").json()  # TestClient runs background tasks before returning
    assert judgement["status"] == "done" and judgement["overall"] == 4.0
    assert client.get("/judgements/unknown").status_code == 404


def test_invalid_searches_are_rejected(client):
    assert client.post("/search", json={"mode": "name", "query": " "}).status_code == 422
    assert client.post("/search", json={"mode": "ingredients", "ingredients": ["", " "]}).status_code == 422
    assert client.post("/search", json={"mode": "nope", "query": "x"}).status_code == 422


def test_a_single_ingredient_finds_dishes_using_it(client):
    result = client.post("/search", json={"mode": "ingredients", "ingredients": ["eggs"]}).json()
    assert len(result["recipes"]) == 5
    assert all("egg" in " ".join(r["matched_ingredients"]) for r in result["recipes"])
    assert result["answer"]["no_match"] is False
    print([r["title"] for r in result["recipes"]])
