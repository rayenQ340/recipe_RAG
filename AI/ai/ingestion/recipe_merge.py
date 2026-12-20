"""
Merging duplicate recipes.

The same recipe can be read twice (overlapping LLM windows), sometimes under different names:
"Cumin-Scented Beef Stew" and "Cumin-Scented Beef Stew Kamounia", or "Tuna and Egg Brik" and "Brik bil tun".
The merged recipe keeps the most complete version, under a title that keeps every name.
"""
import re

from rapidfuzz import fuzz


def _title_key(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", title.lower()).strip()


SAME_STEPS_SCORE = 85            # out of 100: steps this similar = the same recipe, read twice
SAME_STEPS_IF_TITLE_PREFIX = 60  # lower bar when one title is the other plus an extra (local) name
SAME_INGREDIENTS_SHARE = 0.7     # different titles also need 70% of identical ingredient lines


def full_title(recipe: dict) -> str:
    """'Cumin-Scented Beef Stew' + local name 'Kamounia' -> 'Cumin-Scented Beef Stew (Kamounia)'."""
    title, local = recipe["title"].strip(), recipe.get("local_name", "").strip()
    return f"{title} ({local})" if local and local.lower() not in title.lower() else title


def combine_titles(a: str, b: str) -> str:
    """Two names for the same recipe -> one title that keeps both (so both stay searchable)."""
    long, short = (a, b) if len(a) >= len(b) else (b, a)
    if _title_key(long) == _title_key(short) or "(" in long:
        return long
    if _title_key(long).startswith(_title_key(short) + " "):   # 'Kafteji Stew X' style: name + glued local name
        return f"{short} ({long[len(short):].strip()})"
    return f"{long} ({short})"                                    # English name + local name


def _size(recipe: dict) -> int:
    return len(recipe["ingredients"]) + len(recipe["steps"])


def _ingredient_overlap(a: dict, b: dict) -> float:
    lines_a = {_title_key(i) for i in a["ingredients"]}
    lines_b = {_title_key(i) for i in b["ingredients"]}
    return len(lines_a & lines_b) / max(1, len(lines_a | lines_b))


def same_recipe(a: dict, b: dict) -> bool:
    """Same title, or the same steps under different titles (e.g. 'Tuna and Egg Brik' and 'Brik bil tun')."""
    ka, kb = sorted((_title_key(a["title"]), _title_key(b["title"])), key=len)
    if ka == kb:
        return True
    steps = fuzz.ratio(" ".join(a["steps"]).lower(), " ".join(b["steps"]).lower())
    if kb.startswith(ka + " "):  # 'Beef Stew' and 'Beef Stew Kamounia': a local name glued to the title
        return steps >= SAME_STEPS_IF_TITLE_PREFIX
    # Different titles: only the same recipe if the steps AND the ingredient lines are near-identical
    # (similar recipes like 'Fish in Tomato Sauce' / 'Squid in Tomato Sauce' differ in their ingredients).
    return steps >= SAME_STEPS_SCORE and _ingredient_overlap(a, b) >= SAME_INGREDIENTS_SHARE


def merge_recipes(found: list[dict]) -> list[dict]:
    """Merge the copies of each recipe: keep the most complete version, under a title that keeps every name."""
    merged: list[dict] = []
    for recipe in found:
        recipe = {**recipe, "title": full_title(recipe)}
        twin = next((m for m in merged if same_recipe(m, recipe)), None)
        if twin is None:
            merged.append(recipe)
            continue
        title = combine_titles(twin["title"], recipe["title"])
        keep = recipe if _size(recipe) > _size(twin) else twin
        merged[merged.index(twin)] = {**keep, "title": title}
    return merged
