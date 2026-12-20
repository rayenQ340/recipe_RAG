"""
The MCP server (tools over the real knowledge base) and the chef agent that calls it as an MCP client.
The MCP session runs in memory, except in the HTTP test which goes through the app's /mcp endpoint.
"""
import asyncio
import json

import pytest
from fakes import FakeChatModel, FakeChefLLM, FakeEmbedder, FakeGeneratorLLM, FakeJudgeLLM, FakeReranker
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage
from mcp.shared.memory import create_connected_server_and_client_session
from qdrant_client import AsyncQdrantClient

from ai.api.app import create_app
from ai.config import Settings
from ai.factory import build_components
from ai.ingestion.ingest import ingest, recipe_files
from ai.mcp_server.server import create_mcp_server
from ai.schemas import ChatMessage

TOOLS = {"search_recipes_by_name", "search_recipes_by_ingredients", "get_recipe", "top_recipes", "list_categories"}


@pytest.fixture(scope="module")
def settings(tmp_path_factory) -> Settings:
    settings = Settings(_env_file=None, qdrant_url=str(tmp_path_factory.mktemp("qdrant")), embedding_dim=64)
    ingest(settings, recipe_files(settings, None), drop=True, embedder=FakeEmbedder())
    return settings


def components(settings, agent_llm=None):
    """The real components (stand-in models), with the chef talking to the MCP server in memory."""
    holder = {}
    server = create_mcp_server(lambda: holder["c"])
    holder["c"] = build_components(settings, embedder=FakeEmbedder(), reranker=FakeReranker(),
                                   generator_llm=FakeGeneratorLLM(), judge_llm=FakeJudgeLLM(),
                                   agent_llm=agent_llm or FakeChefLLM(),
                                   qdrant=AsyncQdrantClient(path=settings.qdrant_url),
                                   mcp_session=lambda: create_connected_server_and_client_session(server))
    return holder["c"], server


def call_tool(settings, name, args):
    async def run():
        comps, server = components(settings)
        try:
            async with create_connected_server_and_client_session(server) as session:
                return await session.call_tool(name, args)
        finally:
            await comps.close()
    return asyncio.run(run())


def test_mcp_server_lists_its_tools_with_filters(settings):
    async def run():
        comps, server = components(settings)
        async with create_connected_server_and_client_session(server) as session:
            listed = (await session.list_tools()).tools
        await comps.close()
        return {t.name: t for t in listed}
    tools = asyncio.run(run())
    assert set(tools) == TOOLS
    params = tools["search_recipes_by_ingredients"].inputSchema["properties"]
    assert {"ingredients", "vegetarian", "max_heat", "max_time_minutes", "category"} <= set(params)


def test_ingredient_tool_returns_what_you_have_and_need(settings):
    result = call_tool(settings, "search_recipes_by_ingredients",
                       {"ingredients": ["lentils", "onion"], "category": "soup", "limit": 3})
    recipes = result.structuredContent["result"]
    assert not result.isError and recipes[0]["id"] == "spicy_tunisian_food_014"
    assert all(r["category"] == "soup" for r in recipes)
    assert "brown lentil" in recipes[0]["you_have"] and recipes[0]["you_still_need"]
    assert recipes[0]["source"].startswith("Spicy Tunisian Food, p")


def test_get_recipe_and_unknown_ids(settings):
    recipe = call_tool(settings, "get_recipe", {"recipe_id": "tn_021"}).structuredContent
    assert recipe["local_name"] == "Makroudh" and recipe["pages"] == "14" and recipe["steps"]
    missing = call_tool(settings, "get_recipe", {"recipe_id": "nope"})
    assert missing.isError and "No recipe with id" in missing.content[0].text


def test_chef_agent_calls_the_mcp_tools_and_cites_recipes(settings):
    async def run():
        comps, _ = components(settings)
        try:
            return await comps.chef.chat([ChatMessage(role="user", content="makroudh")])
        finally:
            await comps.close()
    reply = asyncio.run(run())
    assert [c.tool for c in reply.tool_calls] == ["search_recipes_by_name", "get_recipe"]
    assert reply.tool_calls[0].args["name"] == "makroudh"
    assert "[tn_021]" in reply.reply
    assert [r.id for r in reply.recipes] == ["tn_021"] and reply.recipes[0].source.endswith("p. 14")


def test_chef_stops_a_model_that_never_answers(settings):
    endless = FakeChatModel(respond=lambda messages: AIMessage(
        content="", tool_calls=[{"name": "top_recipes", "args": {}, "id": f"c{len(messages)}"}]))
    comps, _ = components(settings, agent_llm=endless)
    with TestClient(create_app(comps)) as client:
        response = client.post("/chat", json={"messages": [{"role": "user", "content": "anything"}]})
    assert response.status_code == 502 and "too many steps" in response.json()["detail"]


def test_chat_endpoint_and_mcp_over_http(settings):
    comps, _ = components(settings)
    with TestClient(create_app(comps), base_url="http://localhost:8001") as client:
        chat = client.post("/chat", json={"messages": [{"role": "user", "content": "lentil soup"}]}).json()
        assert chat["recipes"] and chat["tool_calls"][0]["tool"] == "search_recipes_by_name"
        assert client.post("/chat", json={"messages": [{"role": "assistant", "content": "hi"}]}).status_code == 422

        # The MCP endpoint of the running service (what Claude Desktop or the MCP Inspector would call)
        headers = {"Accept": "application/json, text/event-stream"}
        init = client.post("/mcp", headers=headers, json={
            "jsonrpc": "2.0", "id": 1, "method": "initialize",
            "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                       "clientInfo": {"name": "test", "version": "1"}}})
        assert init.status_code == 200 and init.json()["result"]["serverInfo"]["name"] == "tunisian-recipes"
        listed = client.post("/mcp", headers=headers, json={"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        assert {t["name"] for t in listed.json()["result"]["tools"]} == TOOLS
        called = client.post("/mcp", headers=headers, json={
            "jsonrpc": "2.0", "id": 3, "method": "tools/call",
            "params": {"name": "search_recipes_by_name", "arguments": {"name": "makroud", "limit": 2}}})
        found = json.loads(called.json()["result"]["content"][0]["text"])
        assert found["id"] == "tn_021" if isinstance(found, dict) else found[0]["id"] == "tn_021"

        # DNS-rebinding protection: an unknown Host header is refused
        refused = client.post("/mcp", headers={**headers, "Host": "evil.example"},
                              json={"jsonrpc": "2.0", "id": 4, "method": "tools/list"})
        assert refused.status_code in (400, 421)
        foreign_page = client.post("/mcp", headers={**headers, "Origin": "http://evil.example"},
                                   json={"jsonrpc": "2.0", "id": 5, "method": "tools/list"})
        assert foreign_page.status_code in (400, 403)
        inspector = client.post("/mcp", headers={**headers, "Origin": "http://localhost:6274"},
                                json={"jsonrpc": "2.0", "id": 6, "method": "tools/list"})
        assert inspector.status_code == 200
