"""
Script 1/2: cookbook PDFs -> recipe JSON files (data/extracted/<book>.json).

  python -m ai.ingestion.extract_pdfs                       # every PDF in data/pdfs
  python -m ai.ingestion.extract_pdfs --path data/pdfs/My_Book.pdf --reextract

For each PDF:
  1. the layout parser tries first: free and exact for books with clear INGREDIENTS / METHOD sections
  2. otherwise the Groq LLM reads it, 3 pages at a time (EXTRACTION_MODEL, generator key)
Then duplicates are merged and the result is saved. Books already extracted are skipped
(add --reextract to read them again). Check the JSON files, then run script 2: ai.ingestion.ingest
"""
import argparse
import asyncio
import json
import re
from pathlib import Path

from pypdf import PdfReader

from ai.config import Settings, get_settings
from ai.ingestion.layout_parser import parse_layout
from ai.ingestion.llm_extractor import LLMRecipeExtractor
from ai.ingestion.recipe_merge import full_title, merge_recipes
from ai.rag.llm import JSONLLM, LLMConfigError, make_chat_model


def read_pages(pdf_path: Path) -> list[str]:
    return [page.extract_text() or "" for page in PdfReader(pdf_path).pages]


def book_slug(pdf_path: Path, max_words: int = 3) -> str:
    """'e2d42e60-Spicy_Tunisian_Food (1).pdf' -> 'spicy_tunisian_food' (hash prefixes and numbers dropped)."""
    words = [w for w in re.split(r"[^a-z0-9]+", pdf_path.stem.lower()) if w and not re.fullmatch(r"[0-9a-f]{6,}|\d+", w)]
    return "_".join(words[:max_words]) or "book"


def book_title(pdf_path: Path) -> str:
    """'411fd3d1-Spicy_Tunisian_Food (1).pdf' -> 'Spicy Tunisian Food' (shown in citations)."""
    stem = re.sub(r"^[0-9a-f]{6,}-", "", pdf_path.stem)
    return re.sub(r"\s*\(\d+\)$", "", stem).replace("_", " ").strip()


def to_recipe_file(recipes: list[dict], pdf_path: Path, method: str) -> list[dict]:
    """The format read by ai.ingestion.ingest (same as data/recipes/*.json). book + pages are used for citations."""
    slug = book_slug(pdf_path)
    book = book_title(pdf_path)
    return [{
        "id": f"{slug}_{i:03d}",
        "title": full_title(r),
        "description": r.get("description", ""),
        "ingredients": r["ingredients"],
        "ingredient_names": r.get("ingredient_names") or [],
        "steps": r["steps"],
        "book": book,
        "pages": r.get("pages", ""),
        "source": f"{book} ({method})",
    } for i, r in enumerate(recipes, start=1)]


async def extract_book(pdf_path: Path, settings: Settings, window_pages: int) -> list[dict] | None:
    pages = read_pages(pdf_path)
    found = parse_layout(pages)
    if found is not None:
        print(f"  layout parser: {len(found)} recipes (no LLM needed)")
        return to_recipe_file(merge_recipes(found), pdf_path, "layout")

    llm = JSONLLM(make_chat_model(settings.groq_generator_api_key, settings.extraction_model, temperature=0.0,
                                  max_tokens=16384, reasoning_effort="low", max_retries=4))
    extractor = LLMRecipeExtractor(llm, settings.extracted_dir, window_pages=window_pages)
    found = await extractor.extract(pages, book_slug(pdf_path))
    return None if found is None else to_recipe_file(merge_recipes(found), pdf_path, "llm")


def pdf_files(path: Path) -> list[Path]:
    if path.is_dir():
        return sorted(path.glob("*.pdf"))
    if not path.exists():
        raise SystemExit(f"Not found: {path}")
    return [path]


async def run(paths: list[Path], settings: Settings, reextract: bool, window_pages: int) -> None:
    settings.extracted_dir.mkdir(parents=True, exist_ok=True)
    for pdf in paths:
        out = settings.extracted_dir / f"{book_slug(pdf)}.json"
        if out.exists() and not reextract:
            print(f"{pdf.name}: already extracted -> {out.name} (add --reextract to read it again)")
            continue
        print(f"{pdf.name}:")
        recipes = await extract_book(pdf, settings, window_pages)
        if recipes is not None:
            out.write_text(json.dumps(recipes, ensure_ascii=False, indent=1), "utf-8")
            print(f"  -> {len(recipes)} recipes saved to {out}")


def main() -> None:
    settings = get_settings()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--path", type=Path, default=settings.pdf_dir, help="a PDF or a folder of PDFs")
    parser.add_argument("--reextract", action="store_true", help="read books that were already extracted again")
    parser.add_argument("--window-pages", type=int, default=3, help="LLM: pages per call (2 for dense books)")
    args = parser.parse_args()
    try:
        asyncio.run(run(pdf_files(args.path), settings, args.reextract, args.window_pages))
    except LLMConfigError as exc:
        raise SystemExit(f"\nStopped: {exc}\nFix EXTRACTION_MODEL or GROQ_GENERATOR_API_KEY in AI/.env "
                         "and run again (pages already read are kept).")
    print("\nNext: python -m ai.ingestion.ingest")


if __name__ == "__main__":
    main()
