"""
The MCP server: exposes the cookbook knowledge base as tools any MCP client can call
(the app's chef agent, Claude Desktop, the MCP Inspector...).

Tools (all read-only, no LLM inside: the client's model does the talking):
  search_recipes_by_name         hybrid search + reranking on titles and meaning, with metadata filters
  search_recipes_by_ingredients  recipes using the most of the given ingredients, with what is still needed
  get_recipe                     full recipe: ingredients, steps, and where it is printed
  top_recipes                    the most opened recipes
  list_categories                dish types and books, with their number of recipes

Served two ways:
  - inside the AI service, over Streamable HTTP at http://localhost:8001/mcp   (see ai/api/app.py)
  - on its own, over stdio, for desktop clients:  python -m ai.mcp_server       (see __main__.py)
"""
from collections.abc import Callable

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings

from ai.factory import Components
from ai.rag.pipeline import RetrievalConfig
from ai.schemas import Facets, Recipe, RecipeSummary, SearchFilters, SearchMode, SearchQuery

INSTRUCTIONS = """Recipes from Tunisian cookbooks (Tunisian Home Kitchen, Spicy Tunisian Food).
Search by dish name or by the ingredients the user has, then open a recipe with get_recipe to read its steps.
Every recipe has a `source` (book and page): cite it when you use the recipe.
Filters: category (see list_categories), vegetarian, max_heat (0 = not spicy, 5 = very hot), max_time_minutes."""


class RecipeNotFound(Exception):
    pass


def create_mcp_server(components: Callable[[], Components], allowed_hosts: list[str] | None = None,
                      allowed_origins: list[str] | None = None) -> FastMCP:
    """
    components: returns the AI service's components (called at each tool call, so the server can be created
    before they are built, e.g. when mounted in the FastAPI app).
    allowed_hosts: Host headers accepted over HTTP (protection against DNS rebinding); None = no check.
    allowed_origins: Origin headers accepted (browser pages); requests without an Origin always pass.
    """
    security = TransportSecuritySettings(enable_dns_rebinding_protection=allowed_hosts is not None,
                                         allowed_hosts=allowed_hosts or [], allowed_origins=allowed_origins or [])
    mcp = FastMCP("tunisian-recipes", instructions=INSTRUCTIONS, stateless_http=True, json_response=True,
                  transport_security=security)

    async def search(query: SearchQuery, limit: int) -> list[RecipeSummary]:
        hits = await components().pipeline.retrieve(query, RetrievalConfig.HYBRID_RERANK, top_k=limit)
        return [RecipeSummary.from_recipe(hit) for hit in hits]

    @mcp.tool()
    async def search_recipes_by_name(name: str, category: str | None = None, vegetarian: bool | None = None,
                                     max_heat: int | None = None, max_time_minutes: int | None = None,
                                     limit: int = 5) -> list[RecipeSummary]:
        """Find recipes by dish name or description (typos and Tunisian names are fine: "makroud",
        "fish soup", "something sweet with dates"). Optional filters narrow the results."""
        filters = SearchFilters(category=category, vegetarian=vegetarian, max_heat=max_heat,
                                max_time_minutes=max_time_minutes)
        return await search(SearchQuery(mode=SearchMode.NAME, query=name, filters=filters), _clamp(limit))

    @mcp.tool()
    async def search_recipes_by_ingredients(ingredients: list[str], category: str | None = None,
                                            vegetarian: bool | None = None, max_heat: int | None = None,
                                            max_time_minutes: int | None = None,
                                            limit: int = 5) -> list[RecipeSummary]:
        """Find recipes that use the given ingredients (e.g. ["eggs", "harissa", "potato"]). Each result lists
        the ingredients the user has (you_have) and those still needed (you_still_need)."""
        filters = SearchFilters(category=category, vegetarian=vegetarian, max_heat=max_heat,
                                max_time_minutes=max_time_minutes)
        return await search(SearchQuery(mode=SearchMode.INGREDIENTS, ingredients=ingredients, filters=filters),
                            _clamp(limit))

    @mcp.tool()
    async def get_recipe(recipe_id: str) -> Recipe:
        """The full recipe (ingredients with quantities, numbered steps, servings, time, book and pages),
        by the id returned by a search tool."""
        recipe = await components().recipes.get(recipe_id)
        if recipe is None:
            raise RecipeNotFound(f"No recipe with id '{recipe_id}'. Use an id returned by a search tool.")
        return recipe

    @mcp.tool()
    async def top_recipes(limit: int = 10) -> list[RecipeSummary]:
        """The recipes users open the most (a good start when the user has no idea)."""
        return [RecipeSummary.from_recipe(r) for r in await components().recipes.top_recipes(_clamp(limit, 20))]

    @mcp.tool()
    async def list_categories() -> Facets:
        """The dish types (categories) and books, with their number of recipes."""
        return await components().recipes.facets()

    return mcp


def _clamp(limit: int, high: int = 10) -> int:
    return max(1, min(high, limit))
