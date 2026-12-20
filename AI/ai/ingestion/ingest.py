"""
Script 2/2: recipe JSON files -> the Qdrant knowledge base.

  python -m ai.ingestion.ingest --drop      # rebuild from data/recipes/*.json + data/extracted/*.json
  python -m ai.ingestion.ingest --path data/recipes/my_recipes.json

For every recipe: normalize ingredient names, embed "title + ingredients + description",
upsert one Qdrant point (vector + full recipe as payload). Same recipe id = same point,
so running it again updates recipes instead of duplicating them. View counts restart at 0.

Recipe JSON format (a list):
  {"id": "tn_001", "title": "...", "description": "...", "ingredients": ["2 eggs", ...],
   "ingredient_names": ["eggs", ...] (optional), "steps": ["...", ...], "source": "..."}
"""
import argparse
import json
from collections.abc import Iterator
from pathlib import Path

from ai.config import Settings, get_settings
from ai.knowledge_base.qdrant_setup import create_sync_client, ensure_collection, recipe_to_point
from ai.rag.documents import recipe_text
from ai.rag.embeddings import Embedder
from ai.knowledge_base.metadata import enrich
from ai.rag.ingredients import normalize_list


def recipe_files(settings: Settings, path: Path | None) -> list[Path]:
    if path is not None:
        return sorted(path.glob("*.json")) if path.is_dir() else [path]
    folders = (settings.recipes_dir, settings.extracted_dir)
    return sorted(f for folder in folders for f in folder.glob("*.json") if not f.name.endswith(".progress.json"))


def load_recipes(files: list[Path]) -> Iterator[dict]:
    for file in files:
        recipes = json.loads(file.read_text("utf-8"))
        print(f"{file.name}: {len(recipes)} recipes")
        yield from recipes


def prepare(raw: dict) -> dict:
    """Adds the normalized ingredient names used by ingredient search, and the metadata (book, category...)."""
    names = raw.get("ingredient_names") or raw["ingredients"]
    return enrich({**raw, "description": raw.get("description", ""), "source": raw.get("source", ""),
                   "ingredients_normalized": normalize_list(names)})


def batched(items: Iterator[dict], size: int) -> Iterator[list[dict]]:
    batch: list[dict] = []
    for item in items:
        batch.append(item)
        if len(batch) == size:
            yield batch
            batch = []
    if batch:
        yield batch


def ingest(settings: Settings, files: list[Path], drop: bool, embedder: Embedder, batch_size: int = 256) -> int:
    client = create_sync_client(settings)
    try:
        ensure_collection(client, settings, recreate=drop)
        for batch in batched(load_recipes(files), batch_size):
            recipes = [prepare(r) for r in batch]
            vectors = embedder.encode_documents(
                [recipe_text(r["title"], r["ingredients_normalized"], r["description"]) for r in recipes])
            client.upsert(settings.qdrant_collection, points=[recipe_to_point(r, v) for r, v in zip(recipes, vectors)])
        return client.count(settings.qdrant_collection, exact=True).count
    finally:
        client.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--path", type=Path, help="a JSON file or folder (default: data/recipes + data/extracted)")
    parser.add_argument("--drop", action="store_true", help="delete and recreate the collection first")
    args = parser.parse_args()

    settings = get_settings()
    files = recipe_files(settings, args.path)
    if not files:
        raise SystemExit("No recipe JSON file found. Run `python -m ai.ingestion.extract_pdfs` first.")
    print(f"Qdrant: {settings.qdrant_url} | collection: {settings.qdrant_collection}")
    total = ingest(settings, files, args.drop, Embedder(settings.embedding_model))
    print(f"Done. The knowledge base holds {total} recipes.")


if __name__ == "__main__":
    main()
