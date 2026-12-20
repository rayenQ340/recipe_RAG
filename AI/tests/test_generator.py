"""The generator must not answer "no match" when recipes use some of the user's ingredients."""
import asyncio

from ai.rag.generator import RecipeGenerator
from ai.rag.prompts import build_generator_prompt
from ai.schemas import RecipeHit, SearchQuery

SHAKSHOUKA = RecipeHit(id="s15", title="Tunisian Shakshouka", ingredients=["4 eggs", "2 peppers", "3 tomatoes"],
                       ingredients_normalized=["egg", "pepper", "tomato"], steps=["Cook the sauce.", "Add the eggs."],
                       matched_ingredients=["egg"], missing_ingredients=["pepper", "tomato"])
EGGS = SearchQuery(mode="ingredients", ingredients=["eggs"])
NO_MATCH = {"no_match": True, "summary": "No recipe uses only eggs."}
ANSWER = {"no_match": False, "recipe_name": "Tunisian Shakshouka", "source_recipe_ids": ["s15"],
          "missing_ingredients": ["peppers", "tomatoes"], "steps": ["Cook the sauce.", "Add the eggs."]}


class ScriptedLLM:
    def __init__(self, *answers):
        self.answers, self.prompts = list(answers), []

    async def complete_json(self, system, user):
        self.prompts.append(user)
        return self.answers.pop(0)


def test_prompt_shows_what_the_user_has_and_lacks():
    prompt = build_generator_prompt(EGGS, [SHAKSHOUKA])
    assert "Uses the user's: egg" in prompt and "User still needs: pepper, tomato" in prompt


def test_wrong_no_match_is_retried_once_with_a_clear_note():
    llm = ScriptedLLM(NO_MATCH, ANSWER)
    answer = asyncio.run(RecipeGenerator(llm).generate(EGGS, [SHAKSHOUKA]))
    assert answer.recipe_name == "Tunisian Shakshouka" and not answer.no_match
    assert len(llm.prompts) == 2 and "this IS a match" in llm.prompts[1]


def test_real_no_match_is_kept():
    unrelated = SHAKSHOUKA.model_copy(update={"matched_ingredients": [], "missing_ingredients": ["egg", "pepper"]})
    llm = ScriptedLLM(NO_MATCH)
    answer = asyncio.run(RecipeGenerator(llm).generate(SearchQuery(mode="ingredients", ingredients=["chocolate"]), [unrelated]))
    assert answer.no_match and len(llm.prompts) == 1
    name = asyncio.run(RecipeGenerator(ScriptedLLM(NO_MATCH)).generate(SearchQuery(mode="name", query="pizza"), [SHAKSHOUKA]))
    assert name.no_match  # name searches are never retried
