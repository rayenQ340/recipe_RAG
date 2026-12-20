"""Data shapes shared by every part of the AI service (and returned by its API)."""
from enum import Enum

from pydantic import BaseModel, Field, field_validator, model_validator


# ---------------------------------------------------------------- recipes
class Recipe(BaseModel):
    """A recipe as stored in the knowledge base (the payload of a Qdrant point)."""
    id: str
    title: str
    description: str = ""
    ingredients: list[str]               # lines as printed, e.g. "2 large eggs, beaten"
    ingredients_normalized: list[str]    # clean names, e.g. "egg"
    steps: list[str]
    source: str = ""                     # book and pages it came from
    views: int = 0                       # how many times it was opened (drives the "top 10")


class RecipeCard(BaseModel):
    """The short version shown on the home grid."""
    id: str
    title: str
    description: str
    ingredients_preview: list[str]
    ingredient_count: int
    step_count: int
    source: str
    views: int

    @classmethod
    def from_recipe(cls, recipe: Recipe) -> "RecipeCard":
        return cls(id=recipe.id, title=recipe.title, description=recipe.description,
                   ingredients_preview=recipe.ingredients_normalized[:5],
                   ingredient_count=len(recipe.ingredients_normalized), step_count=len(recipe.steps),
                   source=recipe.source, views=recipe.views)


class RecipeHit(Recipe):
    """A retrieved recipe, with its relevance score and (for ingredient search) what you have / lack."""
    score: float = 0.0
    matched_ingredients: list[str] = Field(default_factory=list)
    missing_ingredients: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------- search
class SearchMode(str, Enum):
    NAME = "name"
    INGREDIENTS = "ingredients"


class SearchQuery(BaseModel):
    mode: SearchMode
    query: str = Field(default="", max_length=200)
    ingredients: list[str] = Field(default_factory=list, max_length=30)

    @model_validator(mode="after")
    def check_request(self) -> "SearchQuery":
        self.query = self.query.strip()
        self.ingredients = [i.strip() for i in self.ingredients if i.strip()]
        if self.mode is SearchMode.NAME and len(self.query) < 2:
            raise ValueError("Type at least 2 characters to search by name.")
        if self.mode is SearchMode.INGREDIENTS and not self.ingredients:
            raise ValueError("Add at least one ingredient.")
        return self

    def as_text(self) -> str:
        """Natural-language version of the request (for embeddings, reranking and prompts)."""
        if self.mode is SearchMode.NAME:
            return self.query
        return "A recipe I can cook with: " + ", ".join(self.ingredients)


class GeneratedAnswer(BaseModel):
    """The JSON the generator LLM must return."""
    no_match: bool = False
    recipe_name: str = ""
    summary: str = ""
    source_recipe_ids: list[str] = Field(default_factory=list)
    ingredients_used: list[str] = Field(default_factory=list)
    missing_ingredients: list[str] = Field(default_factory=list)
    substitutions: list[str] = Field(default_factory=list)
    steps: list[str] = Field(default_factory=list)
    tips: list[str] = Field(default_factory=list)


class SearchResult(BaseModel):
    query_id: str
    mode: SearchMode
    answer: GeneratedAnswer
    recipes: list[RecipeHit]


# ---------------------------------------------------------------- judge
class JudgeScores(BaseModel):
    """LLM-as-a-judge output: every criterion from 1 (very poor) to 5 (excellent)."""
    reasoning: str = ""
    faithfulness: int
    relevance: int
    constraint_adherence: int
    completeness: int

    @field_validator("faithfulness", "relevance", "constraint_adherence", "completeness", mode="before")
    @classmethod
    def clamp_1_to_5(cls, value) -> int:
        return max(1, min(5, int(value)))

    @property
    def overall(self) -> float:
        return round((self.faithfulness + self.relevance + self.constraint_adherence + self.completeness) / 4, 2)


class JudgementStatus(str, Enum):
    PENDING = "pending"
    DONE = "done"
    ERROR = "error"


class Judgement(BaseModel):
    query_id: str
    status: JudgementStatus
    scores: JudgeScores | None = None
    overall: float | None = None
    judge_model: str = ""
    error: str | None = None
