"""
Stand-ins for what tests can't use: the Hugging Face models (embedder, reranker) and Groq.
They return the same data shapes as the real ones, so every other part runs for real.
"""
import hashlib
import json
import math
import re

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


class FakeGeneratorLLM:
    """Answers with the first recipe of the context, like a well-behaved generator would."""
    model = "fake-generator"

    def __init__(self):
        self.calls = 0

    async def complete_json(self, system_prompt, user_prompt):
        self.calls += 1
        first = re.search(r"^\[([^\]]+)\] (.+)$", user_prompt, re.M)
        return {"no_match": False, "recipe_name": first.group(2), "summary": "Grounded answer.",
                "source_recipe_ids": [first.group(1)], "ingredients_used": ["2 eggs"],
                "missing_ingredients": [], "substitutions": [], "steps": ["Cook it."], "tips": []}


class FakeJudgeLLM:
    model = "fake-judge"

    async def complete_json(self, system_prompt, user_prompt):
        assert "RETRIEVED RECIPES" in user_prompt and "ASSISTANT ANSWER" in user_prompt
        return json.loads('{"reasoning": "ok", "faithfulness": 5, "relevance": 4, '
                          '"constraint_adherence": 4, "completeness": 3}')
