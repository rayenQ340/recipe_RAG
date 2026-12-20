"""
Stand-ins for what tests can't use: the Hugging Face models (embedder, reranker) and Groq.
They return the same data shapes as the real ones, so every other part runs for real.
"""
import hashlib
import json
import math
import re
from typing import Callable, Union

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult

DIM = 64


class FakeEmbedder:
    """Bag-of-words hashing: texts sharing words get similar vectors (good enough to test retrieval)."""

    def _vector(self, text: str) -> list[float]:
        v = [0.0] * DIM
        for word in re.findall(r"[a-z]+", text.lower()):
            v[int(hashlib.md5(word.encode()).hexdigest(), 16) % DIM] += 1.0
        norm = math.sqrt(sum(x * x for x in v)) or 1.0
        return [x / norm for x in v]

    def encode_documents(self, texts, batch_size=64):
        return [self._vector(t) for t in texts]

    def encode_query(self, text):
        return self._vector(text)

    async def embed_query(self, text):
        return self._vector(text)


class FakeReranker:
    """Keeps the retrieval order (the real cross-encoder would rescore)."""

    async def rerank(self, query, hits):
        return [h.model_copy(update={"score": float(len(hits) - i)}) for i, h in enumerate(hits)]


class FakeChatModel(BaseChatModel):
    """
    A real LangChain chat model whose replies come from a Python function (no network).
    Used as the generator, the judge and the agent model, so every LangChain / LangGraph part runs for real.
    """
    respond: Callable[[list[BaseMessage]], Union[str, AIMessage]]
    model_name: str = "fake-model"
    calls: int = 0
    prompts: list = []

    @property
    def _llm_type(self) -> str:
        return "fake"

    def _generate(self, messages, stop=None, run_manager=None, **kwargs) -> ChatResult:
        self.calls += 1
        self.prompts = [*self.prompts, messages[-1].content]
        reply = self.respond(messages)
        message = reply if isinstance(reply, AIMessage) else AIMessage(content=reply)
        return ChatResult(generations=[ChatGeneration(message=message)])

    def bind_tools(self, tools, **kwargs):
        return self  # tool calls are decided by `respond`


def scripted(*replies, name: str = "fake-scripted") -> FakeChatModel:
    """A fake model that returns the given replies in order (dicts are sent as JSON)."""
    queue = [json.dumps(r) if isinstance(r, dict) else r for r in replies]
    return FakeChatModel(respond=lambda messages: queue.pop(0), model_name=name)


def _generator_reply(messages) -> str:
    """Answers with the first recipe of the context, like a well-behaved generator would."""
    first = re.search(r"^\[1\] (.+)\nid: (\S+)", messages[-1].content, re.M)
    return json.dumps({"no_match": False, "recipe_name": first.group(1), "summary": "Grounded answer [1].",
                       "source_recipe_ids": [first.group(2)], "ingredients_used": ["2 eggs [1]"],
                       "missing_ingredients": [], "substitutions": [], "steps": ["Cook it [1]."], "tips": []})


def _judge_reply(messages) -> str:
    prompt = messages[-1].content
    assert "RETRIEVED RECIPES" in prompt and "ASSISTANT ANSWER" in prompt
    return ('{"reasoning": "ok", "faithfulness": 5, "relevance": 4, '
            '"constraint_adherence": 4, "completeness": 3}')


def FakeGeneratorLLM() -> FakeChatModel:  # noqa: N802 (kept as a "class-like" name used across the tests)
    return FakeChatModel(respond=_generator_reply, model_name="fake-generator")


def FakeJudgeLLM() -> FakeChatModel:  # noqa: N802
    return FakeChatModel(respond=_judge_reply, model_name="fake-judge")


def _tool_json(message: ToolMessage):
    """The JSON items of a tool result (MCP text blocks)."""
    blocks = message.content if isinstance(message.content, list) else [message.content]
    items = []
    for block in blocks:
        text = block.get("text", "") if isinstance(block, dict) else str(block)
        try:
            items.append(json.loads(text))
        except json.JSONDecodeError:
            pass
    return items


def _chef_reply(messages) -> AIMessage:
    """
    A chef that behaves like a good tool-calling model:
    question -> search_recipes_by_name -> get_recipe on the first result -> answer citing [recipe_id].
    """
    last = messages[-1]
    if isinstance(last, HumanMessage):
        return AIMessage(content="", tool_calls=[{"name": "search_recipes_by_name", "id": "call_1",
                                                 "args": {"name": last.content, "limit": 3}}])
    if isinstance(last, ToolMessage) and last.name == "search_recipes_by_name":
        found = _tool_json(last)
        first = found[0][0] if isinstance(found[0], list) else found[0]
        return AIMessage(content="", tool_calls=[{"name": "get_recipe", "id": "call_2",
                                                 "args": {"recipe_id": first["id"]}}])
    recipe = _tool_json(last)[0]
    return AIMessage(content=f"You could cook **{recipe['title']}** [{recipe['id']}]. "
                             f"It takes {len(recipe['steps'])} steps.")


def FakeChefLLM() -> FakeChatModel:  # noqa: N802
    return FakeChatModel(respond=_chef_reply, model_name="fake-chef")


def fake_groq_openai(calls: list | None = None, rate_limited_first: int = 0):
    """
    An httpx transport that answers like Groq's OpenAI-compatible API, for the Ragas metrics:
    every claim is supported, every recipe is useful, the answer fits the question.
    """
    import httpx

    refusals = {"left": rate_limited_first}

    def handler(request):
        if refusals["left"] > 0:  # like Groq when the tokens-per-minute limit is reached
            refusals["left"] -= 1
            return httpx.Response(429, headers={"retry-after": "0"},
                                  json={"error": {"message": "Rate limit reached", "type": "tokens"}})
        body = json.loads(request.content)
        text = json.dumps(body["messages"])
        if calls is not None:
            calls.append(body)
        if "noncommittal" in text:
            out = {"question": "How do I cook makroudh?", "noncommittal": 0}
        elif "verdict" in text and "word-by-word" in text:  # faithfulness: one verdict per claim
            out = {"statements": [{"statement": "Makroudh is filled with dates.", "reason": "in the recipe",
                                   "verdict": 1}]}
        elif "verdict" in text:  # context precision: was this recipe useful?
            out = {"reason": "used for the answer", "verdict": 1}
        else:  # faithfulness: split the answer into claims
            out = {"statements": ["Makroudh is filled with dates."]}
        return httpx.Response(200, json={
            "id": "fake", "object": "chat.completion", "created": 0, "model": body["model"],
            "choices": [{"index": 0, "message": {"role": "assistant", "content": json.dumps(out)},
                         "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}})

    return httpx.AsyncClient(transport=httpx.MockTransport(handler))
