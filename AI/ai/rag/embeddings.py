"""
Local sentence-embedding model (Groq has no embedding endpoint).
Vectors are L2-normalized, so the vector index uses cosine similarity.
"""
import asyncio

from sentence_transformers import SentenceTransformer


class Embedder:
    def __init__(self, model_name: str, query_instruction: str = ""):
        self._model_name = model_name
        self._query_instruction = query_instruction
        self._model: SentenceTransformer | None = None

    @property
    def model(self) -> SentenceTransformer:
        if self._model is None:  # load on first use: keeps startup and tests fast
            self._model = SentenceTransformer(self._model_name)
        return self._model

    def encode_documents(self, texts: list[str], batch_size: int = 64) -> list[list[float]]:
        vectors = self.model.encode(texts, batch_size=batch_size, normalize_embeddings=True,
                                    show_progress_bar=len(texts) > 1000)
        return vectors.tolist()

    def encode_query(self, text: str) -> list[float]:
        # bge models expect an instruction prefix on queries (not on documents).
        vector = self.model.encode(self._query_instruction + text, normalize_embeddings=True)
        return vector.tolist()

    async def embed_query(self, text: str) -> list[float]:
        """Async wrapper: model inference is CPU-bound, so run it off the event loop."""
        return await asyncio.to_thread(self.encode_query, text)
