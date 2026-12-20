"""
Keeps the LLM-judge results for a while, in memory.

The judge runs in the background after an answer is returned, so the website polls for its result.
MongoDB only holds users, so judgements live here and expire after `ttl_s` seconds.
"""
import time

from ai.schemas import Judgement


class JudgementStore:
    def __init__(self, ttl_s: int = 3600, max_items: int = 5000):
        self._items: dict[str, tuple[float, Judgement]] = {}
        self._ttl_s = ttl_s
        self._max_items = max_items

    def put(self, judgement: Judgement) -> None:
        self._evict()
        self._items[judgement.query_id] = (time.monotonic(), judgement)

    def get(self, query_id: str) -> Judgement | None:
        self._evict()
        item = self._items.get(query_id)
        return item[1] if item else None

    def _evict(self) -> None:
        now = time.monotonic()
        expired = [k for k, (t, _) in self._items.items() if now - t > self._ttl_s]
        for key in expired:
            del self._items[key]
        while len(self._items) >= self._max_items:  # oldest first
            del self._items[next(iter(self._items))]
