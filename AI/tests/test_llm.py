from ai.rag.llm import _parse_json


def test_parse_json_ignores_reasoning_tags():
    assert _parse_json('<think>let me check</think>\n{"faithfulness": 5}') == {"faithfulness": 5}
    assert _parse_json('{"a": 1}') == {"a": 1}


def test_reasoning_effort_only_sent_to_gpt_oss_models():
    from ai.rag.llm import GroqJSONClient
    gpt = GroqJSONClient("k", "openai/gpt-oss-120b", reasoning_effort="low", max_completion_tokens=16384)
    qwen = GroqJSONClient("k", "qwen/qwen3.8-27b", reasoning_effort="low")
    assert gpt._extra == {"max_completion_tokens": 16384, "reasoning_effort": "low"}
    assert qwen._extra == {"max_completion_tokens": 8192}
