"""
The AI service's HTTP API (internal: only the backend calls it).

Run from the AI folder:  uvicorn ai.api.app:app --port 8001 --reload
"""
import logging
from contextlib import asynccontextmanager

from fastapi import BackgroundTasks, FastAPI, HTTPException, Query, status

from ai.config import get_settings
from ai.factory import Components, build_components
from ai.mcp_server.server import create_mcp_server
from ai.rag.llm import LLMError
from ai.schemas import ChatReply, ChatRequest, Facets, Judgement, Recipe, RecipeCard, SearchQuery, SearchResult

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("ai")


def create_app(components: Components | None = None) -> FastAPI:
    """`components` lets tests inject stand-ins; normally they are built from AI/.env at startup."""
    settings = components.settings if components and components.settings else get_settings()
    # The MCP server is served by this app at /mcp; its tools use the components built at startup.
    mcp = create_mcp_server(lambda: app.state.c, allowed_hosts=settings.mcp_allowed_hosts,
                            allowed_origins=settings.mcp_allowed_origins)
    mcp_app = mcp.streamable_http_app()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.c = components or build_components(settings)
        count = await app.state.c.recipes.count()
        logger.info("Knowledge base: %d recipes", count)
        if count == 0:
            logger.warning("The knowledge base is empty: run `python -m ai.ingestion.ingest` in the AI folder.")
        async with mcp.session_manager.run():  # the MCP endpoint's request handling
            logger.info("MCP server ready at %s", settings.mcp_url)
            yield
        await app.state.c.close()

    app = FastAPI(title="Recipe AI service", lifespan=lifespan)
    app.router.routes.extend(mcp_app.routes)  # POST/GET /mcp : the Streamable HTTP endpoint

    def c() -> Components:
        return app.state.c

    @app.get("/health")
    async def health() -> dict:
        return {"status": "ok", "recipes": await c().recipes.count()}

    @app.get("/recipes/top", response_model=list[RecipeCard])
    async def top_recipes(limit: int = Query(10, ge=1, le=50)):
        return await c().recipes.top(limit)

    @app.get("/recipes/facets", response_model=Facets)
    async def facets():
        """Categories and books with their recipe counts (for the search filters)."""
        return await c().recipes.facets()

    @app.get("/recipes/{recipe_id}", response_model=Recipe)
    async def get_recipe(recipe_id: str):
        recipe = await c().recipes.get(recipe_id)
        if recipe is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Recipe not found")
        return recipe

    @app.post("/recipes/{recipe_id}/views", status_code=status.HTTP_204_NO_CONTENT)
    async def add_view(recipe_id: str):
        await c().recipes.add_view(recipe_id)

    @app.post("/search", response_model=SearchResult)
    async def search(query: SearchQuery, background: BackgroundTasks):
        try:
            result = await c().search.search(query)
        except LLMError as exc:
            raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"The language model is unavailable: {exc}")
        # The judge runs after the response is sent: no extra waiting for the user.
        background.add_task(c().search.judge_in_background, result.query_id, query, result.answer, result.recipes)
        return result

    @app.post("/chat", response_model=ChatReply)
    async def chat(request: ChatRequest):
        """The chef assistant: a LangGraph agent that answers by calling this service's MCP tools."""
        try:
            return await c().chef.chat(request.messages)
        except LLMError as exc:
            raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"The chef is unavailable: {exc}")

    @app.get("/judgements/{query_id}", response_model=Judgement)
    async def get_judgement(query_id: str):
        judgement = c().search.judgement(query_id)
        if judgement is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "No judgement for this query (it may have expired)")
        return judgement

    return app


app = create_app()
