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
    source: str = ""                     # book it came from, as written in the recipe file
    views: int = 0                       # how many times it was opened (drives the "top 10")
    # Metadata (computed at ingest, see knowledge_base/metadata.py): citations and filters
    book: str = ""
    chapter: str = ""
    pages: str = ""                      # "14" or "19-20"
    local_name: str = ""                 # "Makroudh"
    category: str = ""                   # one of metadata.CATEGORIES
    heat: int = 0                        # 0 (not spicy) to 5
    vegetarian: bool = False
    servings: str = ""                   # "Serves 4", "Makes about 30"
    time_minutes: int | None = None

    @property
    def citation(self) -> str:
        """'Spicy Tunisian Food, p. 12' : where the recipe is printed."""
        where = f"pp. {self.pages}" if "-" in self.pages else (f"p. {self.pages}" if self.pages else "")
        return ", ".join(part for part in (self.book or self.source, self.chapter, where) if part)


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
    book: str = ""
    category: str = ""
    heat: int = 0
    vegetarian: bool = False
    time_minutes: int | None = None

    @classmethod
    def from_recipe(cls, recipe: Recipe) -> "RecipeCard":
        return cls(id=recipe.id, title=recipe.title, description=recipe.description,
                   ingredients_preview=recipe.ingredients_normalized[:5],
                   ingredient_count=len(recipe.ingredients_normalized), step_count=len(recipe.steps),
                   source=recipe.source, views=recipe.views, book=recipe.book, category=recipe.category,
                   heat=recipe.heat, vegetarian=recipe.vegetarian, time_minutes=recipe.time_minutes)


class RecipeHit(Recipe):
    """A retrieved recipe, with its relevance score and (for ingredient search) what you have / lack."""
    score: float = 0.0
    matched_ingredients: list[str] = Field(default_factory=list)
    missing_ingredients: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------- search
class SearchMode(str, Enum):
    NAME = "name"
    INGREDIENTS = "ingredients"


class SearchFilters(BaseModel):
    """Optional metadata filters, applied by every retriever (empty = no filter)."""
    category: str | None = None
    book: str | None = None
    vegetarian: bool | None = None       # True = vegetarian only
    max_heat: int | None = Field(default=None, ge=0, le=5)
    max_time_minutes: int | None = Field(default=None, ge=1)

    def is_empty(self) -> bool:
        return all(v is None for v in self.model_dump().values())

    def matches(self, meta: dict) -> bool:
        """Same rules as the Qdrant filter (see recipe_store.to_qdrant_filter), for data kept in Python."""
        time = meta.get("time_minutes")
        return ((self.category is None or meta.get("category") == self.category)
                and (self.book is None or meta.get("book") == self.book)
                and (self.vegetarian is None or meta.get("vegetarian") == self.vegetarian)
                and (self.max_heat is None or (meta.get("heat") or 0) <= self.max_heat)
                and (self.max_time_minutes is None or (time is not None and time <= self.max_time_minutes)))


class SearchQuery(BaseModel):
    mode: SearchMode
    query: str = Field(default="", max_length=200)
    ingredients: list[str] = Field(default_factory=list, max_length=30)
    filters: SearchFilters = Field(default_factory=SearchFilters)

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


class Citation(BaseModel):
    """A source of the answer: [number] in the answer text -> recipe, book and pages."""
    number: int
    recipe_id: str
    title: str
    book: str
    chapter: str = ""
    pages: str = ""
    text: str                            # ready to display: "Spicy Tunisian Food, p. 12"


class SearchResult(BaseModel):
    query_id: str
    mode: SearchMode
    answer: GeneratedAnswer
    recipes: list[RecipeHit]
    citations: list[Citation] = Field(default_factory=list)
    trace: list[str] = Field(default_factory=list)  # the pipeline steps that ran, in order


# ---------------------------------------------------------------- MCP tools and chef agent
class RecipeSummary(BaseModel):
    """A recipe as returned by the MCP search tools: enough to choose, without the full steps."""
    id: str
    title: str
    category: str
    book: str
    source: str                          # "Spicy Tunisian Food, p. 12"
    time_minutes: int | None
    heat: int
    vegetarian: bool
    ingredients: list[str]               # normalized names
    you_have: list[str] = Field(default_factory=list)       # ingredient search only
    you_still_need: list[str] = Field(default_factory=list)

    @classmethod
    def from_recipe(cls, recipe: "Recipe") -> "RecipeSummary":
        extra = ({"you_have": recipe.matched_ingredients, "you_still_need": recipe.missing_ingredients}
                 if isinstance(recipe, RecipeHit) else {})
        return cls(id=recipe.id, title=recipe.title, category=recipe.category, book=recipe.book,
                   source=recipe.citation, time_minutes=recipe.time_minutes, heat=recipe.heat,
                   vegetarian=recipe.vegetarian, ingredients=recipe.ingredients_normalized, **extra)


class ChatMessage(BaseModel):
    role: str = Field(pattern="^(user|assistant)$")
    content: str = Field(min_length=1, max_length=2000)


class ChatRequest(BaseModel):
    messages: list[ChatMessage] = Field(min_length=1, max_length=30)

    @model_validator(mode="after")
    def ends_with_user(self) -> "ChatRequest":
        if self.messages[-1].role != "user":
            raise ValueError("The last message must be the user's.")
        return self


class ToolCall(BaseModel):
    """One MCP tool the agent called, with its arguments (shown to the user)."""
    tool: str
    args: dict


class ChatReply(BaseModel):
    reply: str                           # may contain recipe ids in brackets: "[tn_021]"
    recipes: list[RecipeSummary]         # the recipes cited in the reply, in order
    tool_calls: list[ToolCall]


# ---------------------------------------------------------------- metadata
class Facet(BaseModel):
    value: str
    count: int


class Facets(BaseModel):
    """The values the filters can take, with how many recipes have each."""
    categories: list[Facet]
    books: list[Facet]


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
