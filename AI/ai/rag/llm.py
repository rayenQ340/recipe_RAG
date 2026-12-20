"""
Thin wrapper around Groq's chat API that always returns parsed JSON.
One instance per API key: the generator and the judge each get their own.
"""
import asyncio
import json
import logging
import re

import groq
from groq import AsyncGroq

logger = logging.getLogger(__name__)

MODELS_HELP = "See the models your key can use: https://console.groq.com/docs/models"


class LLMError(Exception):
    """The LLM could not produce a valid answer (rate limit after retries, invalid JSON...)."""


class LLMConfigError(LLMError):
    """Retrying cannot help (wrong key, unknown model): fix the .env file."""


def _parse_json(content: str) -> dict:
    # Some reasoning models (e.g. Qwen) may put <think>...</think> before the JSON.
    content = re.sub(r"<think>.*?</think>", "", content, flags=re.S).strip()
    return json.loads(content)


class GroqJSONClient:
    def __init__(self, api_key: str, model: str, temperature: float = 0.2, max_retries: int = 3,
                 max_completion_tokens: int = 8192, reasoning_effort: str | None = None):
        """
        max_completion_tokens: room for the answer. Reasoning models (gpt-oss) also spend it on thinking.
        reasoning_effort: "low" / "medium" / "high" for gpt-oss models (less thinking = faster, fewer tokens).
        """
        self._client = AsyncGroq(api_key=api_key)
        self.model = model
        self._temperature = temperature
        self._max_retries = max_retries
        self._extra: dict = {"max_completion_tokens": max_completion_tokens}
        if reasoning_effort and model.startswith("openai/gpt-oss"):  # other models accept other values
            self._extra["reasoning_effort"] = reasoning_effort

    async def complete_json(self, system_prompt: str, user_prompt: str) -> dict:
        last_error: Exception | None = None
        for attempt in range(self._max_retries):
            try:
                response = await self._client.chat.completions.create(
                    model=self.model,
                    temperature=self._temperature,
                    response_format={"type": "json_object"},
                    messages=[{"role": "system", "content": system_prompt},
                              {"role": "user", "content": user_prompt}],
                    **self._extra,
                )
                return _parse_json(response.choices[0].message.content)
            except groq.AuthenticationError as exc:
                raise LLMConfigError(f"Groq rejected the API key used for model '{self.model}'.") from exc
            except (groq.NotFoundError, groq.PermissionDeniedError) as exc:
                raise LLMConfigError(f"Model '{self.model}' is not available with this Groq key. {MODELS_HELP}") from exc
            except (groq.APIError, json.JSONDecodeError) as exc:
                last_error = exc
                logger.warning("Groq call failed (attempt %d/%d): %s", attempt + 1, self._max_retries, exc)
                await asyncio.sleep(2 ** attempt)  # 1s, 2s, 4s...: rides out short rate limits
        raise LLMError(f"Groq call failed after {self._max_retries} attempts: {last_error}")
