"""All prompt text in one file, so it can be read, reviewed and versioned easily."""
import json

from langchain_core.messages import SystemMessage
from langchain_core.prompts import ChatPromptTemplate

from ai.schemas import GeneratedAnswer, RecipeHit, SearchMode, SearchQuery


def describe_request(query: SearchQuery) -> str:
    if query.mode is SearchMode.NAME:
        return f"The user is looking for this recipe: {query.query}"
    return f"The user has these ingredients and wants something to cook: {', '.join(query.ingredients)}"


def format_context(hits: list[RecipeHit]) -> str:
    """
    The retrieved recipes, numbered [1], [2]... (the numbers the answer cites), with their id and source;
    for ingredient searches, also what the user has and lacks for each one.
    """
    blocks = []
    for number, hit in enumerate(hits, start=1):
        steps = "\n".join(f"  {i}. {step}" for i, step in enumerate(hit.steps, start=1))
        fit = ""
        if hit.matched_ingredients:
            fit = (f"Uses the user's: {', '.join(hit.matched_ingredients)}\n"
                   f"User still needs: {', '.join(hit.missing_ingredients) or 'nothing'}\n")
        blocks.append(f"[{number}] {hit.title}\nid: {hit.id} | source: {hit.citation}\n{fit}"
                      "Ingredients:\n- " + "\n- ".join(hit.ingredients) + f"\nSteps:\n{steps}")
    return "\n\n".join(blocks)


# ------------------------------------------------------------------ generator
GENERATOR_SYSTEM = """You are a cooking assistant inside a recipe search app.
You answer ONLY from the recipes given in CONTEXT. Each recipe starts with its number in brackets, e.g. [1],
followed by its id and the book it comes from.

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
6. Cite your sources: put the recipe's number in brackets after the summary, every ingredient and every step,
   e.g. "Fry the onions in the oil [1]." Use only the numbers shown in CONTEXT.

Return ONLY a JSON object with exactly these keys:
{"no_match": bool, "recipe_name": str, "summary": str, "source_recipe_ids": [str],
 "ingredients_used": [str], "missing_ingredients": [str], "substitutions": [str],
 "steps": [str], "tips": [str]}
"ingredients_used" lists the ingredients of the recipe with quantities, e.g. "2 eggs [1]"."""


# LangChain prompt template: the system text is fixed, {request} {context} {note} are filled per search.
# (A SystemMessage object is not parsed as a template, so the JSON braces above need no escaping.)
GENERATOR_PROMPT = ChatPromptTemplate.from_messages([
    SystemMessage(content=GENERATOR_SYSTEM),
    ("human", "REQUEST:\n{request}\n\nCONTEXT:\n{context}{note}"),
])


def generator_variables(query: SearchQuery, hits: list[RecipeHit], note: str = "") -> dict:
    return {"request": describe_request(query), "context": format_context(hits), "note": f"\n\n{note}" if note else ""}


def build_generator_prompt(query: SearchQuery, hits: list[RecipeHit], note: str = "") -> str:
    """The user message the generator receives (handy to read in tests and logs)."""
    return GENERATOR_PROMPT.format_messages(**generator_variables(query, hits, note))[-1].content


# ------------------------------------------------------------------ judge
JUDGE_SYSTEM = """You are a strict evaluator for a recipe assistant built on retrieval-augmented generation.
You receive the user's request, the retrieved recipes (the ONLY allowed source of facts), and the assistant's answer.

Score each criterion from 1 (very poor) to 5 (excellent):
- faithfulness: every ingredient, quantity and step is supported by the retrieved recipes; nothing invented;
  the [n] citations point to the recipe each fact comes from.
- relevance: the answer addresses what the user asked (the dish they named, or a dish they can make).
- constraint_adherence: for ingredient requests, it relies on the user's ingredients and honestly lists what is
  missing; for name requests, it returns that dish (or a clearly labeled close variant).
- completeness: ingredients and steps are complete enough to actually cook the dish.

Be critical: give 5 only if you found no problem at all. Write your reasoning first, then the scores.
Return ONLY JSON: {"reasoning": str, "faithfulness": int, "relevance": int,
"constraint_adherence": int, "completeness": int}"""


JUDGE_PROMPT = ChatPromptTemplate.from_messages([
    SystemMessage(content=JUDGE_SYSTEM),
    ("human", "USER REQUEST:\n{request}\n\nRETRIEVED RECIPES:\n{context}\n\nASSISTANT ANSWER:\n{answer}"),
])


def judge_variables(query: SearchQuery, answer: GeneratedAnswer, hits: list[RecipeHit]) -> dict:
    return {"request": describe_request(query), "context": format_context(hits),
            "answer": json.dumps(answer.model_dump(), ensure_ascii=False, indent=2)}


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
