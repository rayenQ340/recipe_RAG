"""Generation step: turns the retrieved recipes into one grounded answer (Groq key #1)."""
from pydantic import ValidationError

from ai.schemas import GeneratedAnswer, RecipeHit, SearchMode, SearchQuery
from ai.rag.llm import GroqJSONClient, LLMError
from ai.rag.prompts import GENERATOR_SYSTEM, build_generator_prompt


RETRY_NOTE = ("\n\nNOTE: at least one recipe above uses the user's ingredients ({used}). The user will buy what is "
              "missing, so this IS a match: pick the best one, set no_match to false and list the missing ingredients.")


class RecipeGenerator:
    def __init__(self, llm: GroqJSONClient):
        self._llm = llm

    async def generate(self, query: SearchQuery, hits: list[RecipeHit]) -> GeneratedAnswer:
        if not hits:  # nothing retrieved: don't let the LLM make something up
            return GeneratedAnswer(no_match=True, summary="No recipe in the cookbooks matches this request.")
        prompt = build_generator_prompt(query, hits)
        answer = await self._ask(prompt)

        # Safety net: an ingredient search found recipes using the user's ingredients, but the model
        # still said "no match" (e.g. it read the request as "only these ingredients"). Ask once more.
        used = sorted({i for hit in hits for i in hit.matched_ingredients})
        if answer.no_match and query.mode is SearchMode.INGREDIENTS and used:
            answer = await self._ask(prompt + RETRY_NOTE.format(used=", ".join(used)))
        return answer

    async def _ask(self, prompt: str) -> GeneratedAnswer:
        data = await self._llm.complete_json(GENERATOR_SYSTEM, prompt)
        try:
            return GeneratedAnswer.model_validate(data)
        except ValidationError as exc:
            raise LLMError(f"Generator returned JSON in the wrong shape: {exc}") from exc
