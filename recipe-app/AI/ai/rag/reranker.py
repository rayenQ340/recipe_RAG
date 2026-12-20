"""
Cross-encoder reranker.

Retrievers are fast but approximate (they embed query and recipe separately).
A cross-encoder reads the query and each recipe TOGETHER and scores the pair, which is
much more accurate, so we use it on the ~50 fused candidates only.
"""
import asyncio

from sentence_transformers import CrossEncoder

from ai.schemas import RecipeHit
from ai.rag.documents import recipe_text


class Reranker:
    def __init__(self, model_name: str):
        self._model_name = model_name
        self._model: CrossEncoder | None = None

    @property
    def model(self) -> CrossEncoder:
        if self._model is None:
            self._model = CrossEncoder(self._model_name)
        return self._model

    def _score(self, query: str, texts: list[str]) -> list[float]:
        return self.model.predict([(query, text) for text in texts]).tolist()

    async def rerank(self, query: str, hits: list[RecipeHit]) -> list[RecipeHit]:
        if not hits:
            return hits
        texts = [recipe_text(h.title, h.ingredients_normalized, h.description) for h in hits]
        scores = await asyncio.to_thread(self._score, query, texts)
        rescored = [hit.model_copy(update={"score": float(score)}) for hit, score in zip(hits, scores)]
        return sorted(rescored, key=lambda hit: hit.score, reverse=True)
