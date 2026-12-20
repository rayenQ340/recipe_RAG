import asyncio

import httpx
import pytest

from fakes import scripted

from ai.rag.llm import JSONLLM, LLMConfigError, LLMError, _parse_json, make_chat_model


def test_parse_json_ignores_reasoning_tags():
    assert _parse_json('<think>let me check</think>\n{"faithfulness": 5}') == {"faithfulness": 5}
    assert _parse_json('{"a": 1}') == {"a": 1}


def test_reasoning_effort_only_sent_to_gpt_oss_models():
    gpt = make_chat_model("k", "openai/gpt-oss-120b", reasoning_effort="low", max_tokens=16384)
    qwen = make_chat_model("k", "qwen/qwen3.8-27b", reasoning_effort="low")
    assert gpt.reasoning_effort == "low" and gpt.max_tokens == 16384
    assert qwen.reasoning_effort is None


def test_invalid_json_is_retried_then_reported():
    llm = JSONLLM(scripted("not json", '{"ok": true}'))
    assert asyncio.run(llm.complete_json("system", "user")) == {"ok": True}
    with pytest.raises(LLMError):
        asyncio.run(JSONLLM(scripted("no", "still no", "never"), attempts=3).complete_json("s", "u"))


def test_wrong_key_stops_at_once_with_a_clear_error():
    """A real ChatGroq model talking to a fake Groq server that rejects the key."""
    from langchain_groq import ChatGroq
    calls = []

    def reject(request):
        calls.append(request)
        return httpx.Response(401, json={"error": {"message": "Invalid API Key"}})

    chat = ChatGroq(api_key="bad", model="openai/gpt-oss-120b", max_retries=0,
                    http_async_client=httpx.AsyncClient(transport=httpx.MockTransport(reject)))
    with pytest.raises(LLMConfigError, match="rejected the API key"):
        asyncio.run(JSONLLM(chat).complete_json("system", "user"))
    assert len(calls) == 1
