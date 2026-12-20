"""Recipes and search: checks the user is logged in, then forwards to the AI service."""
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Body, Depends, Query

from app.api.deps import get_ai, get_current_user
from app.services.ai_client import AIClient

router = APIRouter(tags=["recipes"], dependencies=[Depends(get_current_user)])


@router.get("/recipes/top")
async def top_recipes(limit: int = Query(10, ge=1, le=50), ai: AIClient = Depends(get_ai)) -> Any:
    """The most viewed recipes, for the home grid."""
    return await ai.top_recipes(limit)


@router.get("/recipes/facets")
async def facets(ai: AIClient = Depends(get_ai)) -> Any:
    """Categories and books with their recipe counts, for the search filters."""
    return await ai.facets()


@router.get("/recipes/{recipe_id}")
async def recipe(recipe_id: str, background: BackgroundTasks, ai: AIClient = Depends(get_ai)) -> Any:
    """Full recipe (how to cook it). Opening it counts as a view, recorded after the response."""
    result = await ai.recipe(recipe_id)
    background.add_task(ai.add_view, recipe_id)
    return result


@router.post("/search")
async def search(body: dict = Body(..., examples=[{"mode": "name", "query": "makroudh"},
                                                  {"mode": "ingredients", "ingredients": ["eggs", "spinach"],
                                                   "filters": {"vegetarian": True, "max_heat": 2}}]),
                 ai: AIClient = Depends(get_ai)) -> Any:
    """RAG search by name or by ingredients. The AI service validates the body."""
    return await ai.search(body)


@router.get("/judgements/{query_id}")
async def judgement(query_id: str, ai: AIClient = Depends(get_ai)) -> Any:
    """The LLM judge's scores for an answer (status 'pending' until it has finished)."""
    return await ai.judgement(query_id)
