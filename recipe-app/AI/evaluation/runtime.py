"""Lets the synchronous evaluation scripts call the async AI components (pipeline, judge)."""
import asyncio
from collections.abc import Coroutine
from typing import Any

from ai.config import get_settings
from ai.factory import Components, build_components
from ai.schemas import SearchQuery


class EvalRuntime:
    def __init__(self):
        self._loop = asyncio.new_event_loop()
        self.c: Components = self.run(self._build())

    async def _build(self) -> Components:
        return build_components(get_settings())  # clients are created inside the loop they will be used on

    def run(self, coro: Coroutine[Any, Any, Any]) -> Any:
        return self._loop.run_until_complete(coro)


def case_to_query(case: dict) -> SearchQuery:
    return SearchQuery(mode=case["mode"], query=case.get("query", ""), ingredients=case.get("ingredients", []))
