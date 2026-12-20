"""The LangGraph check step: a wrong "no match" is sent back to the generator once, with a note."""
import asyncio

from fakes import scripted

from ai.rag.generator import RecipeGenerator
from ai.rag.llm import JSONLLM
from ai.rag.pipeline import RAGPipeline, RetrievalConfig, find_answer_problems
from ai.rag.prompts import build_generator_prompt
from ai.rag.retrievers.candidate import Candidate
from ai.schemas import GeneratedAnswer, Recipe, RecipeHit, SearchQuery

SHAKSHOUKA = Recipe(id="s15", title="Tunisian Shakshouka", ingredients=["4 eggs", "2 peppers", "3 tomatoes"],
                    ingredients_normalized=["egg", "pepper", "tomato"], steps=["Cook the sauce.", "Add the eggs."])
EGGS = SearchQuery(mode="ingredients", ingredients=["eggs"])
NO_MATCH = {"no_match": True, "summary": "No recipe uses only eggs."}
ANSWER = {"no_match": False, "recipe_name": "Tunisian Shakshouka", "source_recipe_ids": ["s15"],
          "missing_ingredients": ["peppers", "tomatoes"], "steps": ["Cook the sauce [1].", "Add the eggs [1]."]}


class OneRecipeStore:
    async def get_many(self, ids):
        return [SHAKSHOUKA] if "s15" in ids else []


class FixedRetriever:
    def __init__(self, ids):
        self.ids = ids

    async def search(self, query, k):
        return [Candidate(i, 1.0) for i in self.ids]


def pipeline(llm, ids=("s15",)) -> RAGPipeline:
    retriever = FixedRetriever(list(ids))
    return RAGPipeline(recipes=OneRecipeStore(), vector_retriever=retriever, title_retriever=retriever,
                       ingredient_retriever=retriever, reranker=None, generator=RecipeGenerator(JSONLLM(llm)),
                       candidate_k=10, context_k=5)


def answer(llm, query, ids=("s15",), **kwargs):
    return asyncio.run(pipeline(llm, ids).answer(query, RetrievalConfig.HYBRID, **kwargs))


def test_prompt_shows_what_the_user_has_and_lacks():
    hit = RecipeHit(**SHAKSHOUKA.model_dump(), matched_ingredients=["egg"], missing_ingredients=["pepper", "tomato"])
    prompt = build_generator_prompt(EGGS, [hit])
    assert "Uses the user's: egg" in prompt and "User still needs: pepper, tomato" in prompt


def test_wrong_no_match_is_retried_once_with_a_clear_note():
    llm = scripted(NO_MATCH, ANSWER)
    out = answer(llm, EGGS)
    assert out.answer.recipe_name == "Tunisian Shakshouka" and not out.answer.no_match
    assert llm.calls == 2 and "this IS a match" in llm.prompts[1]
    assert out.trace == ["retrieve", "rank_by_fit", "select_context", "generate", "check", "generate", "check"]


def test_retry_can_be_switched_off_for_benchmarks():
    llm = scripted(NO_MATCH)
    out = answer(llm, EGGS, allow_retry=False)
    assert out.answer.no_match and llm.calls == 1 and out.generations == 1


def test_real_no_match_is_kept():
    llm = scripted(NO_MATCH)
    out = answer(llm, SearchQuery(mode="ingredients", ingredients=["chocolate"]))
    assert out.answer.no_match and llm.calls == 1
    name = scripted(NO_MATCH)
    assert answer(name, SearchQuery(mode="name", query="pizza")).answer.no_match and name.calls == 1


def test_nothing_retrieved_skips_the_llm():
    llm = scripted()
    out = answer(llm, EGGS, ids=())
    assert out.answer.no_match and llm.calls == 0 and out.trace[-1] == "no_context"


def test_check_finds_problems_only_when_a_retry_can_help():
    hit = RecipeHit(**SHAKSHOUKA.model_dump(), matched_ingredients=["egg"])
    assert find_answer_problems(EGGS, GeneratedAnswer(**NO_MATCH), [hit])
    assert not find_answer_problems(EGGS, GeneratedAnswer(**ANSWER), [hit])


def test_citations_to_unknown_sources_are_retried_then_removed():
    bad = {**ANSWER, "steps": ["Cook the sauce [1].", "Add the eggs [4]."], "source_recipe_ids": ["s15", "x9"]}
    llm = scripted(bad, bad)
    out = answer(llm, SearchQuery(mode="name", query="shakshouka"))
    assert llm.calls == 2 and "not in CONTEXT" in llm.prompts[1]
    assert out.answer.steps == ["Cook the sauce [1].", "Add the eggs ."] and out.answer.source_recipe_ids == ["s15"]
