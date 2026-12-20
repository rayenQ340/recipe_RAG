"""Generation step: turns the retrieved recipes into one grounded answer (Groq key #1)."""
from pydantic import ValidationError

from ai.schemas import GeneratedAnswer, RecipeHit, SearchQuery
from ai.rag.llm import GroqJSONClient, LLMError
from ai.rag.prompts import GENERATOR_SYSTEM, build_generator_prompt


class RecipeGenerator:
    def __init__(self, llm: GroqJSONClient):
        self._llm = llm

    async def generate(self, query: SearchQuery, hits: list[RecipeHit]) -> GeneratedAnswer:
        if not hits:  # nothing retrieved: don't let the LLM make something up
            return GeneratedAnswer(no_match=True, summary="No recipe in the database matches this request.")
        data = await self._llm.complete_json(GENERATOR_SYSTEM, build_generator_prompt(query, hits))
        try:
            return GeneratedAnswer.model_validate(data)
        except ValidationError as exc:
            raise LLMError(f"Generator returned JSON in the wrong shape: {exc}") from exc
