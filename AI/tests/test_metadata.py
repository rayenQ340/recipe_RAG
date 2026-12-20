"""Metadata rules (category, heat, time...), filters and citations."""
from ai.knowledge_base.metadata import book_and_chapter, enrich, minutes_of, servings_of
from ai.rag.citations import build_citations, cited_numbers
from ai.schemas import GeneratedAnswer, RecipeHit, SearchFilters


def test_times_and_servings_are_read_from_the_description():
    assert minutes_of("Heat 3/5 Serves 4 Time: 1 h 30 (or 30 min with canned)") == 90
    assert minutes_of("Time: 25 min + 1 h") == 85
    assert minutes_of("Time: 20 min + 3 days") == 20
    assert minutes_of("no time here") is None
    assert servings_of("Heat 2/5 Serves 6 as a snack Time: 10 min") == "Serves 6 as a snack"
    assert servings_of("Kerkennah | Makes about 30 | Time: 1 h") == "Makes about 30"


def test_book_and_chapter_come_from_the_source():
    assert book_and_chapter("Tunisian Home Kitchen (Soups)") == ("Tunisian Home Kitchen", "Soups")
    assert book_and_chapter("Spicy Tunisian Food (layout)") == ("Spicy Tunisian Food", "")


def test_enrich_classifies_and_keeps_given_values():
    recipe = enrich({"title": "Sweet Lamb Stew with Prunes (Marqa hlouwa)", "description": "Eid.",
                     "ingredients": ["1 kg lamb", "prunes"], "ingredients_normalized": ["lamb", "prune"],
                     "source": "Home (Stews and Tajines)", "pages": "10"})
    assert recipe["category"] == "meat & poultry"  # "sweet" in the title doesn't make it a dessert
    assert recipe["local_name"] == "Marqa hlouwa" and recipe["pages"] == "10" and not recipe["vegetarian"]
    lentils = enrich({"title": "Spicy Lentil Soup", "description": "Heat 2/5", "ingredients": ["lentils"],
                      "ingredients_normalized": ["lentil", "harissa"]})
    assert (lentils["category"], lentils["heat"], lentils["vegetarian"]) == ("soup", 2, True)


def test_filters_match_like_qdrant():
    meta = {"category": "soup", "book": "B", "vegetarian": True, "heat": 2, "time_minutes": 45}
    assert SearchFilters().matches(meta)
    assert SearchFilters(category="soup", vegetarian=True, max_heat=2, max_time_minutes=45).matches(meta)
    assert not SearchFilters(max_heat=1).matches(meta)
    assert not SearchFilters(max_time_minutes=30).matches({**meta, "time_minutes": None})


def test_citations_list_the_sources_of_the_answer():
    hits = [RecipeHit(id=f"r{i}", title=f"Dish {i}", ingredients=["x"], ingredients_normalized=["x"], steps=["s"],
                      book="Spicy Tunisian Food", pages=str(10 + i)) for i in (1, 2, 3)]
    answer = GeneratedAnswer(recipe_name="Dish 2", summary="A soup [2].", steps=["Boil [2].", "Serve [3]."],
                             source_recipe_ids=["r2"])
    assert cited_numbers(answer) == {2, 3}
    citations = build_citations(answer, hits)
    assert [(c.number, c.recipe_id, c.text) for c in citations] == [
        (2, "r2", "Spicy Tunisian Food, p. 12"), (3, "r3", "Spicy Tunisian Food, p. 13")]
