# Data and metadata

## From PDF to Qdrant

```mermaid
flowchart LR
    pdf["data/pdfs/*.pdf"] --> extract["SCRIPT 1<br/>extract_pdfs.py"]
    extract --> layout{"layout parser<br/>works?"}
    layout -- yes --> merge
    layout -- no --> llm["LLM reads 3 pages<br/>at a time (Groq)"] --> merge["merge duplicates"]
    merge --> json["data/extracted/*.json"]
    ready["data/recipes/*.json<br/>(ready-made)"] --> ingest
    json --> ingest["SCRIPT 2<br/>ingest.py"]
    ingest --> norm["normalize ingredients<br/>+ metadata rules"] --> embed["embed<br/>(BGE)"] --> qdrant[(Qdrant)]
```

**Script 1, `python -m ai.ingestion.extract_pdfs`**

- The **layout parser** (`layout_parser.py`) reads books with clear INGREDIENTS / METHOD sections exactly and
  for free. It removes running headers and page numbers and records the **page** each recipe is printed on.
- Otherwise an **LLM** reads the book 3 pages at a time with 1 page of overlap (`llm_extractor.py`), so a
  recipe cut by a page break is read whole in the next window. Progress is saved after each window, so a
  rate limit only pauses the work.
- **Merging** (`recipe_merge.py`) removes the duplicates the overlap creates: same title; or similar steps
  with a matching local name; or very similar steps and ingredient lines.

**Script 2, `python -m ai.ingestion.ingest [--drop]`**

Each recipe gets normalized ingredient names ("2 large eggs, beaten" -> "egg"), its metadata, and one
embedding of "title + ingredients + description". It becomes one Qdrant point: a UUID derived from the
recipe id (so re-ingesting updates instead of duplicating), the vector, and the whole recipe as payload.

## Metadata

Computed at ingest by documented rules, without an LLM (`AI/ai/knowledge_base/metadata.py`). A value already
present in a recipe file wins, so any value can be corrected by hand.

| Field | Used for | Rule |
|---|---|---|
| `book`, `chapter`, `pages` | citations | From the recipe file (the extraction writes book and pages) |
| `local_name` | display | The part of the title in brackets: "Date-Filled Semolina Diamonds (Makroudh)" |
| `category` | filter | Keywords, checked first in the title, then in the chapter name, then by ingredients (fish, meat, or neither). 13 categories: dessert, drink, condiment, soup, salad, starter, couscous, pasta & rice, bread & breakfast, egg dish, fish & seafood, meat & poultry, vegetable dish |
| `heat` (0-5) | filter | As printed ("Heat 3/5"); otherwise 2 if a hot ingredient (harissa, chili...) is used, else 0 |
| `vegetarian` | filter | No meat, poultry, fish or seafood among the ingredients |
| `servings`, `time_minutes` | filter, display | As printed: "Serves 4", "Time: 1 h 30" -> 90 (resting days not counted) |

## Filters

`SearchFilters` (category, book, vegetarian, max heat, max time) is part of every search. The same rules are
applied in two places, and a test checks that they agree:

- in **Qdrant**, as payload conditions with payload indexes (`recipe_store.to_qdrant_filter`), for the
  vector search and the ingredient search;
- in **Python** (`SearchFilters.matches`), for the fuzzy title search, which works on titles held in memory.

`GET /recipes/facets` returns each category and book with its number of recipes; the website builds its
"Type of dish" menu from it.

## The books

| Book | Recipes | How it was read |
|---|---|---|
| Tunisian Home Kitchen | 31 | Ready-made file `data/recipes/tunisian_home_kitchen.json` (pages, servings and times from its PDF) |
| Spicy Tunisian Food | 51 | Layout parser, `data/extracted/spicy_tunisian_food.json` |
| Tunisian Cookbook (BookSumo) | not ingested yet | Needs the LLM extraction: run script 1, then script 2 |
