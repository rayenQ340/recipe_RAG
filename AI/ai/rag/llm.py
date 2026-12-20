"""
The LLM layer, built on LangChain.

- make_chat_model()  creates a LangChain ChatGroq model (one per Groq key: generator, judge, agent...).
- JSONLLM            runs a LangChain chain  prompt template | chat model | output parser  and returns parsed JSON,
                     with retries on bad JSON and clear errors when the key or model is wrong.

Everything above this file only sees LangChain interfaces (BaseChatModel, ChatPromptTemplate), so tests can
plug in any LangChain-compatible fake model.
"""
import asyncio
import json
import logging
import re

import groq
from langchain_core.language_models import BaseChatModel
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import Runnable

logger = logging.getLogger(__name__)

MODELS_HELP = "See the models your key can use: https://console.groq.com/docs/models"

# A prompt template that passes a ready-made system and user text through unchanged (used by the PDF extractor).
RAW_PROMPT = ChatPromptTemplate.from_messages([("system", "{system}"), ("human", "{user}")])


class LLMError(Exception):
    """The LLM could not produce a valid answer (rate limit after retries, invalid JSON...)."""


class LLMConfigError(LLMError):
    """Retrying cannot help (wrong key, unknown model): fix the .env file."""


def _parse_json(content: str) -> dict:
    # Some reasoning models (e.g. Qwen) may put <think>...</think> before the JSON.
    content = re.sub(r"<think>.*?</think>", "", content, flags=re.S).strip()
    data = json.loads(content)
    if not isinstance(data, dict):
        raise json.JSONDecodeError("Expected a JSON object", content, 0)
    return data


def make_chat_model(api_key: str, model: str, temperature: float = 0.2, max_tokens: int = 8192,
                    reasoning_effort: str | None = None, max_retries: int = 3) -> BaseChatModel:
    """
    A LangChain ChatGroq model.
    max_tokens: room for the answer. Reasoning models (gpt-oss) also spend it on thinking.
    reasoning_effort: "low" / "medium" / "high", only sent to gpt-oss models (others accept other values).
    max_retries: Groq's client retries rate limits and server errors by itself, with backoff.
    """
    from langchain_groq import ChatGroq  # imported here so tests never need the Groq package configured

    extra = {"reasoning_effort": reasoning_effort} if reasoning_effort and model.startswith("openai/gpt-oss") else {}
    # An empty key is replaced so the service still starts: the first call then fails with a clear 401 error.
    return ChatGroq(api_key=api_key or "missing-key-check-your-env-file", model=model, temperature=temperature, max_tokens=max_tokens,
                    max_retries=max_retries, **extra)


def json_mode(chat_model: BaseChatModel) -> Runnable:
    """Asks Groq for a JSON object only (fakes used in tests don't need it)."""
    from langchain_groq import ChatGroq
    return chat_model.bind(response_format={"type": "json_object"}) if isinstance(chat_model, ChatGroq) else chat_model


def to_llm_error(exc: groq.APIError, model: str) -> LLMError:
    """A Groq error as an LLMError (LLMConfigError when retrying cannot help)."""
    if isinstance(exc, groq.AuthenticationError):
        return LLMConfigError(f"Groq rejected the API key used for model '{model}'.")
    if isinstance(exc, (groq.NotFoundError, groq.PermissionDeniedError)):
        return LLMConfigError(f"Model '{model}' is not available with this Groq key. {MODELS_HELP}")
    return LLMError(f"Groq call failed for model '{model}': {exc}")


class JSONLLM:
    def __init__(self, chat_model: BaseChatModel, attempts: int = 3):
        self._chat = json_mode(chat_model)
        self.model: str = getattr(chat_model, "model_name", None) or type(chat_model).__name__
        self._attempts = attempts

    async def invoke(self, prompt: ChatPromptTemplate, variables: dict) -> dict:
        """Fills the prompt template, calls the model, parses the JSON. Retries when the JSON is invalid."""
        chain = prompt | self._chat | StrOutputParser()
        last_error: Exception | None = None
        for attempt in range(self._attempts):
            try:
                return _parse_json(await chain.ainvoke(variables))
            except (groq.AuthenticationError, groq.NotFoundError, groq.PermissionDeniedError) as exc:
                raise to_llm_error(exc, self.model) from exc
            except (groq.APIError, json.JSONDecodeError) as exc:
                last_error = exc
                logger.warning("LLM call failed (attempt %d/%d): %s", attempt + 1, self._attempts, exc)
                await asyncio.sleep(2 ** attempt if isinstance(exc, groq.APIError) else 0)
        raise LLMError(f"LLM call failed after {self._attempts} attempts: {last_error}")

    async def complete_json(self, system_prompt: str, user_prompt: str) -> dict:
        return await self.invoke(RAW_PROMPT, {"system": system_prompt, "user": user_prompt})
