"""The chef assistant: checks the user is logged in, then forwards the conversation to the AI service."""
from typing import Any

from fastapi import APIRouter, Body, Depends

from app.api.deps import get_ai, get_current_user
from app.services.ai_client import AIClient

router = APIRouter(tags=["chef"], dependencies=[Depends(get_current_user)])


@router.post("/chat")
async def chat(body: dict = Body(..., examples=[{"messages": [
                   {"role": "user", "content": "I have eggs and harissa, my guest doesn't eat meat"}]}]),
               ai: AIClient = Depends(get_ai)) -> Any:
    """One turn of the conversation (the whole history is sent each time). The AI service validates the body."""
    return await ai.chat(body)
