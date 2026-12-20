"""
Typo-tolerant search on recipe titles, done in Python with rapidfuzz.

All titles are loaded from the knowledge base (Qdrant) into memory once (20,000 titles is about 1 MB), then
every query is matched against them: "spagetti carbonara" -> "Spaghetti Carbonara" (score 97/100).
The cache reloads automatically when the number of recipes changes (e.g. after an ingest).
"""
import asyncio

from rapidfuzz import fuzz, process, utils

from ai.knowledge_base.recipe_store import RecipeStore

MIN_SCORE = 50  # out of 100: below this, a title is not considered a match


class TitleIndex:
    def __init__(self, recipes: RecipeStore):
        self._recipes = recipes
        self._titles: dict[str, str] = {}  # recipe_id -> title
        self._cached_count = -1
        self._lock = asyncio.Lock()

    async def search(self, query: str, limit: int) -> list[tuple[str, float]]:
        await self._refresh_if_needed()
        matches = process.extract(
            query, self._titles,
            scorer=fuzz.WRatio,                # handles typos, word order and partial titles
            processor=utils.default_process,   # lowercase, strip punctuation
            limit=limit, score_cutoff=MIN_SCORE,
        )
        # process.extract on a dict returns (title, score, recipe_id)
        return [(recipe_id, float(score)) for _title, score, recipe_id in matches]

    async def _refresh_if_needed(self) -> None:
        count = await self._recipes.count()
        if count == self._cached_count:
            return
        async with self._lock:  # avoid several requests reloading at the same time
            if count != self._cached_count:
                self._titles = dict(await self._recipes.list_titles())
                self._cached_count = count
