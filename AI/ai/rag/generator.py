"""Generation step: turns the retrieved recipes into one grounded answer (Groq key #1), via a LangChain chain."""
from pydantic import ValidationError

from ai.schemas import GeneratedAnswer, RecipeHit, SearchQuery
from ai.rag.llm import JSONLLM, LLMError
from ai.rag.prompts import GENERATOR_PROMPT, generator_variables


class RecipeGenerator:
    def __init__(self, llm: JSONLLM):
        self._llm = llm

    async def generate(self, query: SearchQuery, hits: list[RecipeHit], note: str = "") -> GeneratedAnswer:
        """One LLM call. `note` is extra guidance added when the pipeline's check step asks for a second try."""
        data = await self._llm.invoke(GENERATOR_PROMPT, generator_variables(query, hits, note))
        try:
            return GeneratedAnswer.model_validate(data)
        except ValidationError as exc:
            raise LLMError(f"Generator returned JSON in the wrong shape: {exc}") from exc
