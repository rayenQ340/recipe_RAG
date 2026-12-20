"""
Ingredient normalization and matching.

The SAME normalize function runs at ingestion (on recipe ingredients) and at query time
(on what the user types), so "2 Large Eggs, beaten" and "eggs" both become "egg".
"""
import re

# Assumed to be in every kitchen: never reported as "missing".
PANTRY_STAPLES = {"salt", "pepper", "black pepper", "water", "oil", "olive oil", "vegetable oil", "sugar"}

_UNITS = {
    "cup", "cups", "c", "tbsp", "tbs", "tablespoon", "tablespoons", "tsp", "teaspoon", "teaspoons",
    "g", "gram", "grams", "kg", "ml", "l", "liter", "liters", "litre", "litres", "millilitre", "millilitres", "oz", "ounce", "ounces", "lb", "lbs",
    "pound", "pounds", "pinch", "dash", "can", "cans", "package", "packages", "pkg", "jar", "slice",
    "slices", "piece", "pieces", "clove", "cloves", "bunch", "handful", "stick", "sticks", "quart", "pint",
    "sheet", "sheets",
}
_DESCRIPTORS = {
    "fresh", "freshly", "chopped", "minced", "diced", "sliced", "large", "small", "medium", "finely",
    "roughly", "coarsely", "grated", "shredded", "beaten", "softened", "melted", "peeled", "cooked",
    "uncooked", "boneless", "skinless", "frozen", "thawed", "drained", "rinsed", "crushed", "optional",
    "divided", "packed", "whole", "halved", "cubed", "to", "taste", "of", "a", "an", "the", "and", "or",
    "for", "about", "plus", "more", "extra", "very", "lightly", "room", "temperature", "cold", "warm", "hot",
    "canned", "ripe", "plain", "serve", "juice", "mild", "little", "few", "well", "frying", "baking",
    "serving", "garnish", "decorate", "decoration", "dusting", "needed", "desired", "if", "into",
    "layering", "greasing", "cover", "cut", "half", "halves", "in", "on", "bone",
}
_SYNONYMS = {
    "scallion": "green onion", "spring onion": "green onion", "coriander": "cilantro",
    "aubergine": "eggplant", "courgette": "zucchini", "capsicum": "bell pepper",
    "garbanzo bean": "chickpea", "minced meat": "ground beef", "caster sugar": "sugar",
    "all purpose flour": "flour", "egg yolk": "egg", "egg white": "egg",
}
_KEEP_PLURAL = {"molasses", "hummus", "couscous", "asparagus", "swiss", "brussels"}
_IRREGULAR = {"chilies": "chili", "chillies": "chili", "leaves": "leaf", "halves": "half"}
_NOT_INGREDIENT = {"sold", "available", "found", "see", "from", "optional"}  # "..., sold in Tunisian shops"


def _singular(word: str) -> str:
    if word in _IRREGULAR:
        return _IRREGULAR[word]
    if word in _KEEP_PLURAL or len(word) <= 3 or word.endswith(("ss", "us")):
        return word
    if word.endswith("ies"):
        return word[:-3] + "y"        # berries -> berry
    if word.endswith("oes"):
        return word[:-2]              # tomatoes -> tomato
    if word.endswith("s"):
        return word[:-1]              # eggs -> egg
    return word


def normalize_ingredient(text: str) -> str:
    """'2 cups finely chopped Tomatoes (ripe)' -> 'tomato'."""
    text = text.lower()
    text = re.sub(r"\(.*?\)", " ", text)  # drop "(ripe)"
    text = text.split(",")[0]             # drop ", beaten"
    words = [w for w in re.findall(r"[a-z]+", text) if w not in _UNITS and w not in _DESCRIPTORS]
    name = " ".join(_singular(w) for w in words)
    return _SYNONYMS.get(name, name)


_LABEL = re.compile(r"^\s*[A-Za-z][A-Za-z ]{0,25}:\s*")   # "Filling: ", "To serve: "
_SPLIT = re.compile(r",|;|\bor\b|\band\b|\bplus\b|\bwith\b", re.I)
_OF_PREFIX = re.compile(r"^(juice|zest|seeds?|leaves|sprigs?|pinch|head|bunch|handful|knob)\s+of\s+", re.I)


def ingredient_names(line: str) -> list[str]:
    """
    Every ingredient in one printed line:
      "Dough: 300 g flour, 100 g butter (melted), pinch of salt" -> ["flour", "butter", "salt"]
      "1 can chickpeas or 200 g dried white beans"               -> ["chickpea", "dried white bean"]
      "8 dates, pitted and chopped"                              -> ["date"]   (preparation words dropped)
    """
    text = _LABEL.sub("", re.sub(r"\(.*?\)", " ", line))
    names = []
    for i, part in enumerate(_SPLIT.split(text)):
        part = part.strip()
        if i > 0 and part.split()[:1] and part.split()[0].lower() in _NOT_INGREDIENT:
            continue
        name = normalize_ingredient(_OF_PREFIX.sub("", part))
        if not name:
            continue
        if i > 0 and all(w.endswith(("ed", "ly")) for w in name.split()):  # "pitted", "lightly toasted"
            continue
        names.append(name)
    return names


def normalize_list(items: list[str]) -> list[str]:
    """Every ingredient name in these lines, normalized, without duplicates, in order."""
    seen, result = set(), []
    for item in items:
        for name in ingredient_names(item):
            if name not in seen:
                seen.add(name)
                result.append(name)
    return result


def search_terms(names: list[str]) -> list[str]:
    """
    Every name plus each of its words: ['brown lentil', 'ground cumin'] -> [..., 'lentil', 'cumin', ...].
    Stored with each recipe so that searching "lentils" finds recipes with "brown lentils".
    """
    return sorted({term for name in names for term in [name, *name.split()]})


def _same_ingredient(a: str, b: str) -> bool:
    """'chicken' matches 'chicken breast' (whole words), 'egg' does not match 'eggplant'."""
    return a == b or f" {a} " in f" {b} " or f" {b} " in f" {a} "


def compare_ingredients(user: list[str], recipe: list[str]) -> tuple[list[str], list[str]]:
    """Both normalized. Returns (recipe ingredients the user has, those they lack, staples excluded)."""
    matched = [r for r in recipe if any(_same_ingredient(u, r) for u in user)]
    missing = [r for r in recipe if r not in matched and r not in PANTRY_STAPLES]
    return matched, missing


def ingredient_fit(user: list[str], matched: list[str], missing: list[str]) -> float:
    """
    How well a recipe fits what the user has, from 0 to 1. The average of:
      - recipe share: how much of the recipe they can already make (matched / non-staple ingredients)
      - user share:   how many of THEIR ingredients the recipe uses (the point of searching by ingredients)
    """
    needed = len(matched) + len(missing)
    recipe_share = len(matched) / needed if needed else 0.0
    used = sum(1 for u in user if any(_same_ingredient(u, m) for m in matched))
    user_share = used / len(user) if user else 0.0
    return (recipe_share + user_share) / 2
