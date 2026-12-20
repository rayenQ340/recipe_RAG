"""How a recipe is turned into text for embedding and reranking (one place, so both stay consistent)."""


def recipe_text(title: str, ingredients: list[str], description: str = "") -> str:
    text = f"{title}. Ingredients: {', '.join(ingredients)}."
    return f"{text} {description}" if description else text
