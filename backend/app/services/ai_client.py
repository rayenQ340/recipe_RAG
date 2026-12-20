"""
Talks to the AI service over HTTP. The backend is the only one allowed to: the website
never calls the AI service directly, so every recipe or search call goes through authentication first.
"""
from typing import Any

import httpx


class AIServiceError(Exception):
    """The AI service answered with an error, or could not be reached (status 503)."""

    def __init__(self, status: int, detail: Any):
        super().__init__(detail)
        self.status = status
        self.detail = detail


class AIClient:
    def __init__(self, base_url: str, timeout_s: float, transport: httpx.AsyncBaseTransport | None = None):
        # `transport` lets tests run the real AI app in-process instead of over the network.
        self._http = httpx.AsyncClient(base_url=base_url, timeout=timeout_s, transport=transport)

    async def close(self) -> None:
        await self._http.aclose()

    async def _call(self, method: str, path: str, **kwargs) -> Any:
        try:
            response = await self._http.request(method, path, **kwargs)
        except httpx.HTTPError as exc:
            raise AIServiceError(503, f"The AI service is unavailable ({exc.__class__.__name__}). Is it running?")
        if response.status_code >= 400:
            try:
                detail = response.json().get("detail", response.text)
            except ValueError:
                detail = response.text
            raise AIServiceError(response.status_code, detail)
        return None if response.status_code == 204 else response.json()

    async def health(self) -> dict:
        return await self._call("GET", "/health")

    async def top_recipes(self, limit: int) -> list[dict]:
        return await self._call("GET", "/recipes/top", params={"limit": limit})

    async def facets(self) -> dict:
        return await self._call("GET", "/recipes/facets")

    async def recipe(self, recipe_id: str) -> dict:
        return await self._call("GET", f"/recipes/{recipe_id}")

    async def add_view(self, recipe_id: str) -> None:
        await self._call("POST", f"/recipes/{recipe_id}/views")

    async def search(self, body: dict) -> dict:
        return await self._call("POST", "/search", json=body)

    async def chat(self, body: dict) -> dict:
        return await self._call("POST", "/chat", json=body)

    async def judgement(self, query_id: str) -> dict:
        return await self._call("GET", f"/judgements/{query_id}")
