"""
Recipe metadata: where a recipe comes from (for citations) and what kind of dish it is (for filters).

Computed once at ingest time, with simple documented rules (no LLM), and stored in the Qdrant payload:

  book, chapter, pages   where it is printed: used to cite the source of an answer ("Spicy Tunisian Food, p. 12")
  local_name             the Tunisian name printed with the title ("Makroudh")
  category               one of CATEGORIES, from keywords in the title / chapter (first rule that matches wins)
  heat                   0-5. Printed by some books ("Heat 3/5"); otherwise 2 if a hot ingredient is used, else 0
  vegetarian             no meat, poultry, fish or seafood among the ingredients
  servings, time_minutes as printed ("Serves 4", "Time: 1 h 30" -> 90)

Fields already present in a recipe file win over the computed ones, so a value can be corrected by hand.
"""
import re

CATEGORIES = ["dessert", "drink", "condiment", "soup", "salad", "starter", "couscous", "pasta & rice",
              "bread & breakfast", "egg dish", "fish & seafood", "meat & poultry", "vegetable dish"]

# (category, keywords) checked in this order, first against the title, then against the book's chapter name,
# then by ingredients (fish, meat, or neither). Keywords are matched as whole words.
_CATEGORY_RULES: list[tuple[str, tuple[str, ...]]] = [
    ("dessert", ("sweets", "dessert", "pudding", "cookies", "cookie", "shortbread", "makroudh", "pastry triangles",
                 "sweet couscous", "assida", "assidat", "bouza", "mhalbia", "ghraiba", "cake", "baklawa")),
    ("drink", ("lemonade", "tea", "citronnade", "juice", "drink", "drinks")),
    ("condiment", ("harissa arbi", "homemade harissa", "spice blend", "tabil", "chili paste", "pickles", "torchi",
                   "preserved", "condiments", "hrous")),
    ("soup", ("soup", "soups", "chorba", "lablabi")),
    ("salad", ("salad", "slata", "mechouia")),
    ("starter", ("brik", "dip", "starters", "marinated olives", "plate", "roasted chickpeas", "snack")),
    ("pasta & rice", ("pasta", "makrouna", "nwasser", "rice", "chakhchoukha")),
    ("couscous", ("couscous", "kosksi", "borzguen")),
    ("bread & breakfast", ("bread", "breads", "breakfast", "flatbread", "mlawi", "kesra", "bun", "fricasse",
                           "sandwich", "chapati", "bsissa", "patties", "mbatten")),
    ("egg dish", ("shakshouka", "chakchouka", "ojja", "tajine", "kafteji", "omelette")),
]

_MEAT = {"lamb", "beef", "veal", "chicken", "turkey", "merguez", "liver", "meat", "mutton", "sausage", "kid",
         "goat", "quail", "pigeon", "duck", "rabbit", "camel", "osban", "kadid", "bone", "thigh", "drumstick"}
_SEAFOOD = {"fish", "tuna", "sardine", "squid", "octopus", "shrimp", "prawn", "calamari", "mullet", "bream",
            "sea", "anchovy", "mackerel", "cod", "clam", "mussel", "seafood", "grouper", "bass"}
_HOT = {"harissa", "chili", "chilli", "cayenne", "hrous", "jalapeno"}

_HEAT = re.compile(r"\bheat\s*(\d)\s*/\s*5", re.I)
_SERVINGS = re.compile(r"\b((?:serves|makes|fills)\s+[^|.]*?)(?=\s+time\b|\s*\||\.|$)", re.I)
_TIME = re.compile(r"\btime:\s*([^|(]+)", re.I)
_DURATION = re.compile(r"(\d+)\s*(h|hours?|min|minutes?|days?)?", re.I)


def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-z]+", text.lower()))


def _has_keyword(text: str, keyword: str) -> bool:
    return re.search(rf"\b{re.escape(keyword)}\b", text.lower()) is not None


def split_title(title: str) -> tuple[str, str]:
    """'Date-Filled Semolina Diamonds (Makroudh)' -> ('Date-Filled Semolina Diamonds', 'Makroudh')."""
    m = re.match(r"^(.*?)\s*\(([^()]+)\)\s*$", title)
    return (m.group(1), m.group(2)) if m else (title, "")


def category_of(title: str, chapter: str, ingredients: list[str]) -> str:
    for text in (title, chapter):
        for category, keywords in _CATEGORY_RULES:
            if any(_has_keyword(text, k) for k in keywords):
                return category
    words = _words(" ".join(ingredients))
    if words & _SEAFOOD:
        return "fish & seafood"
    if words & _MEAT:
        return "meat & poultry"
    return "vegetable dish"


def is_vegetarian(ingredients: list[str]) -> bool:
    words = _words(" ".join(ingredients))
    return not (words & _MEAT or words & _SEAFOOD)


def heat_of(description: str, ingredients: list[str]) -> int:
    printed = _HEAT.search(description)
    if printed:
        return int(printed.group(1))
    return 2 if _words(" ".join(ingredients)) & _HOT else 0


def minutes_of(text: str) -> int | None:
    """'1 h 30 (or 30 min with canned)' -> 90, '25 min + 1 h' -> 85, '20 min + 3 days' -> 20 (days ignored)."""
    m = _TIME.search(text)
    if not m:
        return None
    total, last_unit = 0, None
    for number, unit in _DURATION.findall(m.group(1)):
        unit = (unit or "").lower()
        if unit.startswith("day"):
            continue  # resting time, not cooking time
        if unit.startswith("h"):
            total += int(number) * 60
        elif unit.startswith("min") or last_unit == "h":  # "1 h 30": the bare 30 is minutes
            total += int(number)
        last_unit = "h" if unit.startswith("h") else unit or last_unit
    return total or None


def servings_of(text: str) -> str:
    m = _SERVINGS.search(text)
    return m.group(1).strip() if m else ""


def book_and_chapter(source: str) -> tuple[str, str]:
    """'Tunisian Home Kitchen (Soups)' -> ('Tunisian Home Kitchen', 'Soups'); extraction tags are not chapters."""
    m = re.match(r"^(.*?)(?:,\s*pages?\s*[\d-]+)?\s*(?:\(([^()]+)\))?\s*$", source)
    book, extra = (m.group(1).strip(), m.group(2) or "") if m else (source, "")
    return book, "" if extra in ("layout", "llm") else extra


def enrich(recipe: dict) -> dict:
    """The recipe with every metadata field filled (fields already in the recipe are kept)."""
    book, chapter = book_and_chapter(recipe.get("source", ""))
    _, local_name = split_title(recipe["title"])
    names = recipe.get("ingredients_normalized") or recipe.get("ingredients", [])
    text = recipe.get("description", "")
    computed = {
        "book": book,
        "chapter": chapter,
        "pages": "",
        "local_name": local_name,
        "category": category_of(recipe["title"], recipe.get("chapter") or chapter, names),
        "heat": heat_of(text, names),
        "vegetarian": is_vegetarian(names),
        "servings": servings_of(text),
        "time_minutes": minutes_of(text),
    }
    return {**computed, **{k: v for k, v in recipe.items() if v not in (None, "") or k not in computed}}
