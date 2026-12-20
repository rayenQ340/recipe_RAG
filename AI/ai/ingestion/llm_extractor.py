"""
Extraction of recipes from messy PDF text with the Groq LLM (used when the layout parser can't read a book).

PDF text is often out of order (titles after directions, nutrition boxes in the middle), so:
  1. cut the pages into overlapping windows (a recipe crossing a page break is seen whole)
  2. ask the LLM for the COMPLETE recipes of each window, as JSON
  3. the caller merges duplicates (see recipe_merge.py)

Progress is saved after every window (<book>.progress.json): after a rate limit or Ctrl+C,
the next run continues where it stopped.
"""
import asyncio
import json
from pathlib import Path

from ai.rag.llm import GroqJSONClient, LLMConfigError, LLMError
from ai.rag.prompts import EXTRACTION_SYSTEM, build_extraction_prompt

MIN_WINDOW_CHARS = 200  # skip windows with almost no text (covers, photo pages)


def page_windows(pages: list[str], size: int = 3, step: int = 2) -> list[tuple[int, int, str]]:
    """[(first_page, last_page, text)], 1-based pages, with a page marker before each page."""
    windows = []
    for start in range(0, len(pages), step):
        chunk = pages[start:start + size]
        text = "\n".join(f"--- page {start + i + 1} ---\n{page}" for i, page in enumerate(chunk))
        if sum(len(p.strip()) for p in chunk) >= MIN_WINDOW_CHARS:
            windows.append((start + 1, start + len(chunk), text))
        if start + size >= len(pages):
            break
    return windows


def is_complete(recipe: dict) -> bool:
    return bool(recipe.get("title", "").strip() and recipe.get("ingredients") and recipe.get("steps"))


class LLMRecipeExtractor:
    def __init__(self, llm: GroqJSONClient, progress_dir: Path, delay_s: float = 2.0, window_pages: int = 3):
        self._llm = llm
        self._progress_dir = progress_dir
        self._delay_s = delay_s  # pause between calls, to stay under Groq's free-tier limits
        self._window, self._step = window_pages, max(1, window_pages - 1)  # windows overlap by 1 page

    async def extract(self, pages: list[str], book: str) -> list[dict] | None:
        """All complete recipes found (in page order), or None if some windows failed: run again to finish."""
        self._progress_dir.mkdir(parents=True, exist_ok=True)
        progress_path = self._progress_dir / f"{book}.progress.json"
        done: dict[str, list[dict]] = json.loads(progress_path.read_text("utf-8")) if progress_path.exists() else {}

        windows = page_windows(pages, self._window, self._step)
        print(f"  LLM extraction: {len(windows)} page windows ({len(done)} already done)")
        failed = 0
        for first, last, text in windows:
            key = f"{first}-{last}"
            if key in done:
                continue
            try:
                data = await self._llm.complete_json(EXTRACTION_SYSTEM, build_extraction_prompt(text))
            except LLMConfigError:
                raise  # wrong key or model: every window would fail the same way
            except LLMError as exc:
                failed += 1
                print(f"  pages {key}: failed ({exc}), will retry on the next run")
                continue
            done[key] = [{**r, "pages": key} for r in data.get("recipes", []) if is_complete(r)]
            progress_path.write_text(json.dumps(done, ensure_ascii=False), "utf-8")
            print(f"  pages {key}: {len(done[key])} recipe(s)")
            await asyncio.sleep(self._delay_s)

        if failed:
            print(f"  -> {failed} window(s) failed. Run the same command again to finish this book.")
            return None
        progress_path.unlink(missing_ok=True)
        # Page order (not processing order), so the result is the same whether or not the run was resumed.
        return [r for key in sorted(done, key=lambda k: int(k.split("-")[0])) for r in done[key]]
