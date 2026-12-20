"""LLM-as-a-judge: scores a generated answer against the retrieved recipes (Groq key #2)."""
from pydantic import ValidationError

from ai.schemas import GeneratedAnswer, JudgeScores, RecipeHit, SearchQuery
from ai.rag.llm import GroqJSONClient, LLMError
from ai.rag.prompts import JUDGE_SYSTEM, build_judge_prompt


class RecipeJudge:
    def __init__(self, llm: GroqJSONClient):
        self._llm = llm

    @property
    def model(self) -> str:
        return self._llm.model

    async def evaluate(self, query: SearchQuery, answer: GeneratedAnswer, hits: list[RecipeHit]) -> JudgeScores:
        data = await self._llm.complete_json(JUDGE_SYSTEM, build_judge_prompt(query, answer, hits))
        try:
            return JudgeScores.model_validate(data)
        except ValidationError as exc:
            raise LLMError(f"Judge returned JSON in the wrong shape: {exc}") from exc
