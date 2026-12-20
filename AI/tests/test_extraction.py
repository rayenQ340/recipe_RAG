"""PDF extraction: the layout parser on the real books, the LLM extractor with a fake LLM, and merging."""
import asyncio
from pathlib import Path

import pytest

from ai.config import DATA_DIR
from ai.ingestion.extract_pdfs import book_slug, read_pages, to_recipe_file
from ai.ingestion.layout_parser import parse_layout
from ai.ingestion.llm_extractor import LLMRecipeExtractor, page_windows
from ai.ingestion.recipe_merge import merge_recipes
from ai.rag.llm import LLMConfigError, LLMError

SPICY = DATA_DIR / "pdfs" / "Spicy_Tunisian_Food.pdf"
BOOKSUMO = DATA_DIR / "pdfs" / "Tunisian_Cookbook_BookSumo.pdf"


def test_layout_parser_reads_every_recipe_of_the_spicy_book():
    recipes = parse_layout(read_pages(SPICY))
    assert len(recipes) == 51
    salad = recipes[4]
    assert salad["title"] == "Grilled Pepper and Tomato Salad" and salad["local_name"] == "Salade mechouia"
    assert salad["ingredients"][0] == "3 long green peppers" and len(salad["steps"]) == 5
    text = " ".join(s for r in recipes for s in r["steps"] + r["ingredients"])
    assert "Spicy Tunisian Kitchen" not in text and "Putting it together" not in text  # no headers / closing pages


def test_layout_parser_declines_a_scrambled_book_so_the_llm_reads_it():
    assert parse_layout(read_pages(BOOKSUMO)) is None


def test_recipe_file_format_and_slugs():
    recipes = to_recipe_file([{"title": "Beef Stew", "local_name": "Kamounia", "ingredients": ["beef"],
                               "steps": ["Cook."], "pages": "3-5"}], Path("411fd3d1-Spicy_Food (1).pdf"), "llm")
    assert recipes[0]["id"] == "spicy_food_001" and recipes[0]["title"] == "Beef Stew (Kamounia)"
    assert recipes[0]["book"] == "Spicy Food" and recipes[0]["pages"] == "3-5"
    assert recipes[0]["source"] == "Spicy Food (llm)"
    assert book_slug(Path("e2d42e60-tunisian-cookbook-enjoy-2nbsped-979.pdf")) == "tunisian_cookbook_enjoy"


def test_windows_overlap_and_skip_empty_pages():
    pages = ["x" * 300] * 5 + ["", "", ""]
    assert [(a, b) for a, b, _ in page_windows(pages)] == [(1, 3), (3, 5), (5, 7)]
    assert [(a, b) for a, b, _ in page_windows(["x" * 300] * 4, 2, 1)] == [(1, 2), (2, 3), (3, 4)]


SOUP = {"title": "Lentil Soup", "ingredients": ["lentils"], "steps": ["Simmer"]}
OMELETTE = {"title": "Omelette", "ingredients": ["2 eggs", "salt"], "steps": ["Beat", "Cook"]}


class FakeLLM:
    def __init__(self, answers):
        self.answers, self.calls = answers, 0

    async def complete_json(self, system, user):
        self.calls += 1
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


def extract(tmp_path, llm):
    return asyncio.run(LLMRecipeExtractor(llm, tmp_path, delay_s=0).extract(["text " * 100] * 5, "book"))


def test_llm_extractor_resumes_after_a_failure(tmp_path):
    assert extract(tmp_path, FakeLLM([{"recipes": [SOUP]}, LLMError("rate limit")])) is None
    llm = FakeLLM([{"recipes": [OMELETTE, {"title": "Cut", "ingredients": [], "steps": ["x"]}]}])
    found = extract(tmp_path, llm)
    assert llm.calls == 1 and [r["title"] for r in found] == ["Lentil Soup", "Omelette"]  # incomplete one dropped
    assert not (tmp_path / "book.progress.json").exists()


def test_llm_extractor_stops_on_wrong_model_or_key(tmp_path):
    llm = FakeLLM([LLMConfigError("model not found"), {"recipes": []}])
    with pytest.raises(LLMConfigError):
        extract(tmp_path, llm)
    assert llm.calls == 1


def test_merge_keeps_both_names_but_not_similar_dishes():
    steps = ["Fold the pastry around the tuna and egg.", "Fry until golden on both sides."]
    sauce = lambda x: ["Warm the oil, add garlic and harissa, then the tomatoes.", f"Add the {x} and simmer 10 minutes."]
    found = [
        {"title": "Tuna and Egg Brik", "ingredients": ["brik", "tuna", "egg"], "steps": steps},
        {"title": "Brik bil tun", "ingredients": ["brik", "tuna", "egg"], "steps": steps},
        {"title": "Beef Stew", "ingredients": ["beef"], "steps": ["Brown the beef with cumin."]},
        {"title": "Beef Stew Kamounia", "ingredients": ["beef"], "steps": ["Brown the beef with cumin, then simmer."]},
        {"title": "Fish in Tomato Sauce", "ingredients": ["600 g fish", "3 garlic cloves", "1 tbsp harissa"], "steps": sauce("fish")},
        {"title": "Squid in Tomato Sauce", "ingredients": ["800 g squid", "3 garlic cloves", "1 tbsp harissa", "1 lemon"], "steps": sauce("squid")},
    ]
    assert [r["title"] for r in merge_recipes(found)] == [
        "Tuna and Egg Brik (Brik bil tun)", "Beef Stew (Kamounia)", "Fish in Tomato Sauce", "Squid in Tomato Sauce"]
