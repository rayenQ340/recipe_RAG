"""Backend: auth with the user store, protection of every route, forwarding to the AI service (mocked)."""
import json

import httpx
import pytest
from fakes import InMemoryUserRepository
from fastapi.testclient import TestClient

from app.main import create_app
from app.services.ai_client import AIClient

AI_CALLS: list[tuple[str, str]] = []


def fake_ai(request: httpx.Request) -> httpx.Response:
    AI_CALLS.append((request.method, request.url.path))
    path = request.url.path
    if path == "/health":
        return httpx.Response(200, json={"status": "ok", "recipes": 82})
    if path == "/recipes/top":
        return httpx.Response(200, json=[{"id": f"r{i}"} for i in range(int(request.url.params["limit"]))])
    if path == "/recipes/missing":
        return httpx.Response(404, json={"detail": "Recipe not found"})
    if path == "/recipes/facets":
        return httpx.Response(200, json={"categories": [{"value": "soup", "count": 9}], "books": []})
    if path.endswith("/views"):
        return httpx.Response(204)
    if path.startswith("/recipes/"):
        return httpx.Response(200, json={"id": path.split("/")[-1], "steps": ["Cook"]})
    if path == "/search":
        body = json.loads(request.content)
        if body.get("query") == "llm-down":
            return httpx.Response(502, json={"detail": "The language model is unavailable"})
        return httpx.Response(200, json={"query_id": "q1", "echo": body})
    if path == "/chat":
        return httpx.Response(200, json={"reply": "Try Makroudh [tn_021].", "echo": json.loads(request.content)})
    if path == "/judgements/q1":
        return httpx.Response(200, json={"query_id": "q1", "status": "done", "overall": 4.0})
    return httpx.Response(404, json={"detail": "Not Found"})


@pytest.fixture
def client():
    ai = AIClient("http://ai", 5, transport=httpx.MockTransport(fake_ai))
    with TestClient(create_app(users=InMemoryUserRepository(), ai=ai)) as test_client:
        yield test_client


def register(client, email="rayen@example.com"):
    return client.post("/api/auth/register", json={"name": "Rayen", "email": email, "password": "secret123"})


def test_register_logs_in_and_me_works(client):
    response = register(client)
    assert response.status_code == 201 and "access_token" in response.cookies
    assert client.get("/api/auth/me").json()["name"] == "Rayen"


def test_duplicate_email_and_bad_password_and_validation(client):
    register(client)
    assert register(client, "RAYEN@example.com").status_code == 409
    assert client.post("/api/auth/login", json={"email": "rayen@example.com", "password": "nope"}).status_code == 401
    assert client.post("/api/auth/register", json={"name": "x", "email": "bad", "password": "secret123"}).status_code == 422
    assert client.post("/api/auth/register", json={"name": "x", "email": "a@b.co", "password": "short"}).status_code == 422


def test_logout_then_everything_is_protected(client):
    register(client)
    assert client.post("/api/auth/logout").status_code == 204
    client.cookies.clear()
    for method, path in [("GET", "/api/auth/me"), ("GET", "/api/recipes/top"), ("GET", "/api/recipes/tn_001"),
                         ("POST", "/api/search"), ("GET", "/api/judgements/q1")]:
        assert client.request(method, path, json={}).status_code == 401, path


def test_bearer_token_works_too(client):
    token = register(client).cookies["access_token"]
    client.cookies.clear()
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 200


def test_forwards_to_the_ai_service_and_counts_views(client):
    register(client)
    AI_CALLS.clear()
    assert len(client.get("/api/recipes/top").json()) == 10
    assert client.get("/api/recipes/tn_021").json()["id"] == "tn_021"
    assert ("POST", "/recipes/tn_021/views") in AI_CALLS  # opening a recipe counts a view
    body = {"mode": "ingredients", "ingredients": ["eggs"], "filters": {"vegetarian": True}}
    assert client.post("/api/search", json=body).json()["echo"] == body
    AI_CALLS.clear()
    assert client.get("/api/recipes/facets").json()["categories"][0]["value"] == "soup"
    assert AI_CALLS == [("GET", "/recipes/facets")]  # not mistaken for a recipe id, and not counted as a view
    assert client.get("/api/judgements/q1").json()["overall"] == 4.0


def test_chef_chat_is_protected_and_forwarded(client):
    body = {"messages": [{"role": "user", "content": "something sweet"}]}
    assert client.post("/api/chat", json=body).status_code == 401
    register(client)
    assert client.post("/api/chat", json=body).json()["echo"] == body


def test_ai_errors_are_passed_on_clearly(client):
    register(client)
    assert client.get("/api/recipes/missing").json() == {"detail": "Recipe not found"}
    response = client.post("/api/search", json={"mode": "name", "query": "llm-down"})
    assert response.status_code == 502 and "language model" in response.json()["detail"]


def test_ai_service_down_gives_503():
    down = AIClient("http://127.0.0.1:9", 2)  # nothing listens there
    with TestClient(create_app(users=InMemoryUserRepository(), ai=down)) as client:
        register(client)
        response = client.get("/api/recipes/top")
        assert response.status_code == 503 and "AI service is unavailable" in response.json()["detail"]
        assert client.get("/api/health").json()["ai"]["status"] == "down"
