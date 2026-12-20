"""All prompt text in one file, so it can be read, reviewed and versioned easily."""
import json

from ai.schemas import GeneratedAnswer, RecipeHit, SearchMode, SearchQuery


def describe_request(query: SearchQuery) -> str:
    if query.mode is SearchMode.NAME:
        return f"The user is looking for this recipe: {query.query}"
    return f"The user has these ingredients and wants something to cook: {', '.join(query.ingredients)}"


def format_context(hits: list[RecipeHit]) -> str:
    """The retrieved recipes; for ingredient searches, also what the user has and lacks for each one."""
    blocks = []
    for hit in hits:
        steps = "\n".join(f"  {i}. {step}" for i, step in enumerate(hit.steps, start=1))
        fit = ""
        if hit.matched_ingredients:
            fit = (f"Uses the user's: {', '.join(hit.matched_ingredients)}\n"
                   f"User still needs: {', '.join(hit.missing_ingredients) or 'nothing'}\n")
        blocks.append(f"[{hit.id}] {hit.title}\n{fit}Ingredients:\n- " + "\n- ".join(hit.ingredients)
                      + f"\nSteps:\n{steps}")
    return "\n\n".join(blocks)


# ------------------------------------------------------------------ generator
GENERATOR_SYSTEM = """You are a cooking assistant inside a recipe search app.
You answer ONLY from the recipes given in CONTEXT. Each recipe starts with its id in brackets, e.g. [r_123].

Rules:
1. Choose the single best recipe in CONTEXT for the user's request.
2. Every ingredient, quantity and step you write must come from the chosen context recipe(s). Never invent.
3. If the user gave ingredients: they want a dish they can cook WITH them, and they will buy what's missing.
   Any recipe that uses at least one of their ingredients is a valid answer: pick the one that uses the most
   of them ("Uses the user's" in CONTEXT) and needs the fewest extra items ("User still needs").
   List in "missing_ingredients" every ingredient of the recipe the user did not mention
   (ignore salt, pepper, water, oil, sugar). You may suggest "substitutions" from general cooking knowledge.
   Never answer no_match just because the recipe needs other ingredients too.
4. Set "no_match" to true ONLY if no recipe in CONTEXT is the requested dish (name search) or uses any of
   the user's ingredients (ingredient search). Then explain why in "summary".
5. "source_recipe_ids" must contain the exact ids of the recipes you used.

Return ONLY a JSON object with exactly these keys:
{"no_match": bool, "recipe_name": str, "summary": str, "source_recipe_ids": [str],
 "ingredients_used": [str], "missing_ingredients": [str], "substitutions": [str],
 "steps": [str], "tips": [str]}
"ingredients_used" lists the ingredients of the recipe with quantities, e.g. "2 eggs"."""


def build_generator_prompt(query: SearchQuery, hits: list[RecipeHit]) -> str:
    return f"REQUEST:\n{describe_request(query)}\n\nCONTEXT:\n{format_context(hits)}"


# ------------------------------------------------------------------ judge
JUDGE_SYSTEM = """You are a strict evaluator for a recipe assistant built on retrieval-augmented generation.
You receive the user's request, the retrieved recipes (the ONLY allowed source of facts), and the assistant's answer.

Score each criterion from 1 (very poor) to 5 (excellent):
- faithfulness: every ingredient, quantity and step is supported by the retrieved recipes; nothing invented.
- relevance: the answer addresses what the user asked (the dish they named, or a dish they can make).
- constraint_adherence: for ingredient requests, it relies on the user's ingredients and honestly lists what is
  missing; for name requests, it returns that dish (or a clearly labeled close variant).
- completeness: ingredients and steps are complete enough to actually cook the dish.

Be critical: give 5 only if you found no problem at all. Write your reasoning first, then the scores.
Return ONLY JSON: {"reasoning": str, "faithfulness": int, "relevance": int,
"constraint_adherence": int, "completeness": int}"""


def build_judge_prompt(query: SearchQuery, answer: GeneratedAnswer, hits: list[RecipeHit]) -> str:
    return (f"USER REQUEST:\n{describe_request(query)}\n\n"
            f"RETRIEVED RECIPES:\n{format_context(hits)}\n\n"
            f"ASSISTANT ANSWER:\n{json.dumps(answer.model_dump(), ensure_ascii=False, indent=2)}")


# ------------------------------------------------------------------ ingestion: PDF -> recipes
EXTRACTION_SYSTEM = """You extract recipes from raw text copied out of cookbook PDF pages.
The text may be out of order (a title after its directions, nutrition facts in the middle of a list),
and contains page numbers, running headers and lines broken in the middle of a sentence.

For EVERY recipe that is complete in the text (it has a title, an ingredient list and preparation steps):
- Copy the ingredients and steps faithfully. Join lines that were broken. Do not invent, translate or add anything.
- Ignore nutrition facts, page numbers, headers and decorative text.
- "title": the main recipe name exactly as printed (usually the English name), WITHOUT any local name.
- "local_name": the local (Tunisian, Arabic or French) name printed with the recipe, e.g. "Kamounia", or "".
- "description": one short line with any servings, time or note given in the text (or "").
- "ingredient_names": the plain name of each ingredient, without quantity or preparation
  ("2 large eggs, beaten" -> "eggs"), in the same order as "ingredients".
Skip any recipe that is cut off (missing its title, its ingredients or its steps):
it will be read in full from the neighbouring pages.

Return ONLY JSON:
{"recipes": [{"title": str, "local_name": str, "description": str, "ingredients": [str],
              "ingredient_names": [str], "steps": [str]}]}
If there is no complete recipe, return {"recipes": []}."""


def build_extraction_prompt(pages_text: str) -> str:
    return f"PAGES TEXT:\n{pages_text}"
