from ai.rag.ingredients import compare_ingredients, ingredient_fit, normalize_ingredient, normalize_list


def test_normalize_strips_quantities_units_and_descriptors():
    assert normalize_ingredient("2 large Eggs, beaten") == "egg"
    assert normalize_ingredient("3 cups finely chopped tomatoes (ripe)") == "tomato"
    assert normalize_ingredient("1 tbsp grated ginger") == "ginger"
    assert normalize_ingredient("800 g canned tomatoes") == "tomato"
    assert normalize_ingredient("1.5 litres water") == "water"


def test_normalize_handles_plurals_and_synonyms():
    assert normalize_ingredient("berries") == "berry"
    assert normalize_ingredient("scallions") == "green onion"
    assert normalize_ingredient("couscous") == "couscous"


def test_normalize_list_dedupes_and_keeps_order():
    assert normalize_list(["Eggs", "egg", "", "Spinach"]) == ["egg", "spinach"]


def test_compare_matches_whole_words_and_ignores_staples():
    matched, missing = compare_ingredients(["chicken", "egg"], ["chicken breast", "eggplant", "salt", "rice"])
    assert matched == ["chicken breast"]
    assert missing == ["eggplant", "rice"]  # salt is a pantry staple


def test_ingredient_fit_averages_recipe_share_and_user_share():
    assert ingredient_fit(["egg", "spinach"], ["egg", "spinach"], []) == 1.0
    assert ingredient_fit(["egg", "spinach"], ["egg"], ["feta"]) == 0.5     # 1/2 of the recipe, 1/2 of mine
    assert ingredient_fit(["lentil"], ["brown lentil"], ["carrot"]) == 0.75  # 1/2 of the recipe, all of mine
    assert ingredient_fit([], [], []) == 0.0


def test_search_terms_include_single_words():
    from ai.rag.ingredients import search_terms
    assert search_terms(["brown lentil", "ground cumin", "egg"]) == [
        "brown", "brown lentil", "cumin", "egg", "ground", "ground cumin", "lentil"]


def test_one_line_can_hold_several_ingredients():
    from ai.rag.ingredients import ingredient_names
    assert ingredient_names("Dough: 300 g flour, 100 g butter (melted), pinch of salt") == ["flour", "butter", "salt"]
    assert ingredient_names("1 tbsp harissa or paprika") == ["harissa", "paprika"]
    assert ingredient_names("8 dates, pitted and chopped") == ["date"]
    assert ingredient_names("Seeds of 1 pomegranate") == ["pomegranate"]
    assert ingredient_names("50 g melted butter (if baking) or oil for frying") == ["butter", "oil"]
    assert ingredient_names("To decorate: pistachios, almonds, a few dried rose petals") == ["pistachio", "almond", "dried rose petal"]
    assert ingredient_names("Juice of 1 lemon, salt") == ["lemon", "salt"]
