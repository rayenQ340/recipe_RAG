"""
Free, exact extraction for cookbooks with a regular layout (no LLM call).

It works when every recipe looks like this in the PDF text:

    5. Grilled Pepper and Tomato Salad      <- numbered title
    Salade mechouia                          <- optional local name
    Heat 3/5 / Serves 4 / Time: 40 min       <- optional details
    INGREDIENTS
    - 3 long green peppers                   <- one "- " line per ingredient
    METHOD
    1. Char the peppers...                   <- numbered steps
    Tip: ...                                 <- optional

`parse_layout` returns None when the book doesn't follow this layout well enough
(e.g. text out of order); the extractor then falls back to the LLM.
"""
import re
from collections import Counter

INGREDIENTS_MARK = re.compile(r"^(ingredients)\s*:?$", re.I)
METHOD_MARK = re.compile(r"^(method|directions|instructions|preparation)\s*:?$", re.I)
NUMBERED = re.compile(r"^(\d{1,3})[.)]\s+(.+)$")
DETAIL = re.compile(r"^(heat\b|serves\b|servings?\b|time\b|prep\b|cook\b|makes\b|yield\b)", re.I)
TIP = re.compile(r"^(tip|note)s?\s*:", re.I)
PAGE_NUMBER = re.compile(r"^(page\s*)?\d{1,4}$", re.I)

MIN_RECIPES = 3
MIN_SUCCESS_SHARE = 0.8  # at least 80% of the INGREDIENTS markers must give a complete recipe


def _clean_lines(pages: list[str]) -> tuple[list[str], list[int]]:
    """
    Join the pages and drop running headers/footers (lines repeated on most pages) and page numbers.
    Returns the lines and, for each line, the page it is on (1-based), so recipes can cite their pages.
    """
    per_page = [[l.strip() for l in p.splitlines() if l.strip()] for p in pages]
    # Headers and footers sit in the first/last 2 lines of a page and repeat on most pages
    # (digits masked, so "My Book Page 6" and "My Book Page 7" count as the same line).
    def mask(line: str) -> str:
        return re.sub(r"\d+", "#", line)

    edges = Counter(mask(l) for lines in per_page for l in set(lines[:2] + lines[-2:]))
    repeated = {m for m, n in edges.items() if len(pages) >= 4 and n >= len(pages) * 0.5
                and not INGREDIENTS_MARK.match(m) and not METHOD_MARK.match(m)}
    kept = [(l, page) for page, lines in enumerate(per_page, start=1) for l in lines
            if mask(l) not in repeated and not PAGE_NUMBER.match(l)]
    return [l for l, _ in kept], [page for _, page in kept]


def _is_chapter_heading(line: str) -> bool:
    """'3. Soups and Chorbas': numbered, short, no final period."""
    m = NUMBERED.match(line)
    return bool(m) and len(m.group(2).split()) <= 6 and not line.endswith(".")


def _collect(lines: list[str], start: int, end: int, item: re.Pattern) -> list[str]:
    """
    Items starting with `item`; a wrapped line is joined to the previous item.
    An unnumbered line after a finished sentence is not a wrap: it ends the list
    (e.g. the book's closing "Putting it together" section after the last recipe).
    """
    items: list[str] = []
    for line in lines[start:end]:
        m = item.match(line)
        if m:
            items.append(m.group(m.lastindex).strip())
        elif items and (not items[-1].endswith((".", "!", "?")) or not line[0].isupper()):
            items[-1] += " " + line
        elif items:
            break
    return items


def _parse_one(lines: list[str], mark: int, end: int) -> dict | None:
    # Title: nearest numbered line above the INGREDIENTS marker (within 6 lines).
    title_idx = next((i for i in range(mark - 1, max(-1, mark - 7), -1) if NUMBERED.match(lines[i])), None)
    method = next((i for i in range(mark + 1, end) if METHOD_MARK.match(lines[i])), None)
    if title_idx is None or method is None:
        return None
    header = lines[title_idx + 1:mark]
    local = [l for l in header if not DETAIL.match(l)]
    details = [l for l in header if DETAIL.match(l)]

    tip_idx = next((i for i in range(method + 1, end) if TIP.match(lines[i])), end)
    tip = " ".join(lines[tip_idx:end]) if tip_idx < end else ""
    ingredients = _collect(lines, mark + 1, method, re.compile(r"^[-•*]\s*(.+)$"))
    steps = _collect(lines, method + 1, tip_idx, NUMBERED)
    if len(ingredients) < 2 or not steps:
        return None
    return {
        "title": NUMBERED.match(lines[title_idx]).group(2).strip(),
        "local_name": " ".join(local[:1]),
        "description": " | ".join(details + ([tip] if tip else [])),
        "ingredients": ingredients,
        "steps": steps,
    }


def parse_layout(pages: list[str]) -> list[dict] | None:
    lines, line_pages = _clean_lines(pages)
    marks = [i for i, l in enumerate(lines) if INGREDIENTS_MARK.match(l)]
    if len(marks) < MIN_RECIPES:
        return None

    # Each recipe ends where the next one's title block starts (minus any chapter heading just before it).
    starts = []
    for mark in marks:
        title = next((i for i in range(mark - 1, max(-1, mark - 7), -1) if NUMBERED.match(lines[i])), mark)
        starts.append(title)
    recipes = []
    for n, mark in enumerate(marks):
        end = starts[n + 1] if n + 1 < len(marks) else len(lines)
        while end - 1 > mark and _is_chapter_heading(lines[end - 1]):
            end -= 1
        recipe = _parse_one(lines, mark, end)
        if recipe:
            first, last = line_pages[starts[n]], line_pages[end - 1]
            recipes.append({**recipe, "pages": str(first) if first == last else f"{first}-{last}"})

    if len(recipes) < MIN_RECIPES or len(recipes) < MIN_SUCCESS_SHARE * len(marks):
        return None
    return recipes
