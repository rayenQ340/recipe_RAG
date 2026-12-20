"""
The RAG pipeline, as a LangGraph state graph.

    START -> retrieve -> [rerank] -> [rank_by_fit] -> select_context -> generate -> check -> END
                                                            |                ^          |
                                                            |                +- retry --+   (at most once)
                                                            +-> no_context -> END           (nothing retrieved)
                                                            +-> END                         (retrieval only)

  retrieve        vector retriever + keyword retriever (fuzzy titles for names, overlap for ingredients),
                  fused with Reciprocal Rank Fusion, then loaded with matched / missing ingredients
  rerank          cross-encoder rescoring                       (only for config HYBRID_RERANK)
  rank_by_fit     ingredient search: blend relevance with "how much of it can I cook now"
  select_context  keep the top-k recipes for the generator
  generate        Groq generator (LangChain chain) -> grounded JSON answer
  check           validates the answer (wrong "no match", citations to sources not in the context); if a
                  second try can fix it, loops back to generate with a note explaining the problem

The bracketed steps are chosen by conditional edges, so RetrievalConfig lets the evaluation scripts compare
the pipeline with and without each component, using the same graph.
"""
import asyncio
import operator
from dataclasses import dataclass, field
from enum import Enum
from typing import Annotated, TypedDict

from langgraph.graph import END, START, StateGraph

from ai.knowledge_base.recipe_store import RecipeStore
from ai.rag.citations import citation_problems, strip_invalid_markers
from ai.rag.generator import RecipeGenerator
from ai.rag.ingredients import compare_ingredients, ingredient_fit, normalize_list
from ai.rag.reranker import Reranker
from ai.rag.retrievers.candidate import Candidate
from ai.rag.retrievers.fusion import reciprocal_rank_fusion
from ai.rag.retrievers.ingredient_retriever import IngredientRetriever
from ai.rag.retrievers.title_retriever import TitleRetriever
from ai.rag.retrievers.vector_retriever import VectorRetriever
from ai.schemas import GeneratedAnswer, RecipeHit, SearchMode, SearchQuery

INGREDIENT_FIT_WEIGHT = 0.4  # 0 = pure relevance, 1 = pure "can I cook it with what I have"
MAX_GENERATIONS = 2          # first answer + at most one corrected retry

NO_CONTEXT_ANSWER = GeneratedAnswer(no_match=True, summary="No recipe in the cookbooks matches this request.")
WRONG_NO_MATCH_NOTE = ("NOTE: at least one recipe above uses the user's ingredients ({used}). The user will buy what "
                       "is missing, so this IS a match: pick the best one, set no_match to false and list the "
                       "missing ingredients.")


class RetrievalConfig(str, Enum):
    VECTOR_ONLY = "vector_only"        # semantic search alone (baseline)
    HYBRID = "hybrid"                  # semantic + keyword, fused with RRF
    HYBRID_RERANK = "hybrid_rerank"    # hybrid + cross-encoder reranking (production default)


class PipelineState(TypedDict, total=False):
    """What flows between the graph's nodes. Each node returns only the keys it changes."""
    query: SearchQuery
    config: RetrievalConfig
    top_k: int
    generate: bool          # False = stop after retrieval (evaluation)
    allow_retry: bool       # False = no check/retry loop (to measure what it brings)
    hits: list[RecipeHit]
    answer: GeneratedAnswer
    generations: int
    retry_note: str
    trace: Annotated[list[str], operator.add]  # node names in the order they ran (shown in the UI)


@dataclass
class RAGOutput:
    answer: GeneratedAnswer
    hits: list[RecipeHit]
    trace: list[str] = field(default_factory=list)
    generations: int = 0


class RAGPipeline:
    def __init__(
        self,
        recipes: RecipeStore,
        vector_retriever: VectorRetriever,
        title_retriever: TitleRetriever,
        ingredient_retriever: IngredientRetriever,
        reranker: Reranker,
        generator: RecipeGenerator,
        candidate_k: int,
        context_k: int,
    ):
        self._recipes = recipes
        self._vector = vector_retriever
        self._title = title_retriever
        self._ingredient = ingredient_retriever
        self._reranker = reranker
        self._generator = generator
        self._candidate_k = candidate_k
        self._context_k = context_k
        self.graph = self._build_graph()

    # ---------------------------------------------------------------- public API
    async def retrieve(self, query: SearchQuery, config: RetrievalConfig = RetrievalConfig.HYBRID_RERANK,
                       top_k: int | None = None) -> list[RecipeHit]:
        state = await self.graph.ainvoke({"query": query, "config": config, "top_k": top_k or self._context_k,
                                          "generate": False, "trace": []})
        return state["hits"]

    async def answer(self, query: SearchQuery, config: RetrievalConfig = RetrievalConfig.HYBRID_RERANK,
                     allow_retry: bool = True) -> RAGOutput:
        state = await self.graph.ainvoke({"query": query, "config": config, "top_k": self._context_k,
                                          "generate": True, "allow_retry": allow_retry, "generations": 0,
                                          "trace": []})
        return RAGOutput(answer=state["answer"], hits=state["hits"], trace=state["trace"],
                         generations=state.get("generations", 0))

    def mermaid(self) -> str:
        """The graph as a Mermaid diagram (used in docs/)."""
        return self.graph.get_graph().draw_mermaid()

    # ---------------------------------------------------------------- the graph
    def _build_graph(self):
        g = StateGraph(PipelineState)
        g.add_node("retrieve", self._retrieve)
        g.add_node("rerank", self._rerank)
        g.add_node("rank_by_fit", self._rank_by_fit)
        g.add_node("select_context", self._select_context)
        g.add_node("no_context", self._no_context)
        g.add_node("generate", self._generate)
        g.add_node("check", self._check)

        g.add_edge(START, "retrieve")
        g.add_conditional_edges("retrieve", _after_retrieve, ["rerank", "rank_by_fit", "select_context"])
        g.add_conditional_edges("rerank", _after_rerank, ["rank_by_fit", "select_context"])
        g.add_edge("rank_by_fit", "select_context")
        g.add_conditional_edges("select_context", _after_select, ["generate", "no_context", END])
        g.add_edge("no_context", END)
        g.add_edge("generate", "check")
        g.add_conditional_edges("check", _after_check, ["generate", END])
        return g.compile()

    # ---------------------------------------------------------------- nodes
    async def _retrieve(self, state: PipelineState) -> dict:
        query, config, k = state["query"], state["config"], self._candidate_k
        if config is RetrievalConfig.VECTOR_ONLY:
            candidates = await self._vector.search(query, k)
        else:
            keyword_retriever = self._title if query.mode is SearchMode.NAME else self._ingredient
            vector_ranking, keyword_ranking = await asyncio.gather(
                self._vector.search(query, k), keyword_retriever.search(query, k))
            candidates = reciprocal_rank_fusion([vector_ranking, keyword_ranking])[:k]
        return {"hits": await self._load_hits(candidates, query), "trace": ["retrieve"]}

    async def _rerank(self, state: PipelineState) -> dict:
        return {"hits": await self._reranker.rerank(state["query"].as_text(), state["hits"]), "trace": ["rerank"]}

    async def _rank_by_fit(self, state: PipelineState) -> dict:
        user = normalize_list(state["query"].ingredients)
        return {"hits": rank_by_ingredient_fit(state["hits"], user), "trace": ["rank_by_fit"]}

    async def _select_context(self, state: PipelineState) -> dict:
        return {"hits": state["hits"][: state["top_k"]], "trace": ["select_context"]}

    async def _no_context(self, state: PipelineState) -> dict:
        """Nothing retrieved: don't let the LLM make something up."""
        return {"answer": NO_CONTEXT_ANSWER, "trace": ["no_context"]}

    async def _generate(self, state: PipelineState) -> dict:
        answer = await self._generator.generate(state["query"], state["hits"], note=state.get("retry_note", ""))
        return {"answer": answer, "generations": state.get("generations", 0) + 1, "retry_note": "",
                "trace": ["generate"]}

    async def _check(self, state: PipelineState) -> dict:
        """
        Finds problems a second generation can fix (wrong "no match", citations to unknown sources).
        An empty retry_note means the answer is accepted; when no retry is left, bad citations are removed.
        """
        problems = find_answer_problems(state["query"], state["answer"], state["hits"])
        can_retry = state.get("allow_retry", True) and state["generations"] < MAX_GENERATIONS
        if problems and can_retry:
            return {"retry_note": "\n".join(problems), "trace": ["check"]}
        return {"retry_note": "", "answer": strip_invalid_markers(state["answer"], state["hits"]), "trace": ["check"]}

    # ---------------------------------------------------------------- helpers
    async def _load_hits(self, candidates: list[Candidate], query: SearchQuery) -> list[RecipeHit]:
        scores = {c.recipe_id: c.score for c in candidates}
        recipes = await self._recipes.get_many(list(scores))
        user_ingredients = normalize_list(query.ingredients)

        hits = []
        for recipe in recipes:
            matched, missing = (compare_ingredients(user_ingredients, recipe.ingredients_normalized)
                                if user_ingredients else ([], []))
            hits.append(RecipeHit(**recipe.model_dump(), score=scores[recipe.id],
                                  matched_ingredients=matched, missing_ingredients=missing))
        return hits


# -------------------------------------------------------------------- routing (conditional edges)
def _needs_fit(state: PipelineState) -> bool:
    return state["query"].mode is SearchMode.INGREDIENTS and state["config"] is not RetrievalConfig.VECTOR_ONLY


def _after_retrieve(state: PipelineState) -> str:
    if state["config"] is RetrievalConfig.HYBRID_RERANK:
        return "rerank"
    return _after_rerank(state)


def _after_rerank(state: PipelineState) -> str:
    return "rank_by_fit" if _needs_fit(state) else "select_context"


def _after_select(state: PipelineState) -> str:
    if not state.get("generate"):
        return END
    return "generate" if state["hits"] else "no_context"


def _after_check(state: PipelineState) -> str:
    return "generate" if state.get("retry_note") else END


# -------------------------------------------------------------------- pure functions (unit-tested)
def find_answer_problems(query: SearchQuery, answer: GeneratedAnswer, hits: list[RecipeHit]) -> list[str]:
    """Problems in a generated answer, each written as a note the generator can act on."""
    problems = []
    used = sorted({i for hit in hits for i in hit.matched_ingredients})
    if answer.no_match and query.mode is SearchMode.INGREDIENTS and used:
        # The model read the request as "ONLY these ingredients", but recipes use some of them.
        problems.append(WRONG_NO_MATCH_NOTE.format(used=", ".join(used)))
    return problems + citation_problems(answer, hits)


def rank_by_ingredient_fit(hits: list[RecipeHit], user: list[str]) -> list[RecipeHit]:
    """final = (1 - w) * relevance (min-max normalized) + w * ingredient fit."""
    if not hits:
        return hits
    low, high = min(h.score for h in hits), max(h.score for h in hits)
    spread = (high - low) or 1.0

    def blended(hit: RecipeHit) -> float:
        relevance = (hit.score - low) / spread
        fit = ingredient_fit(user, hit.matched_ingredients, hit.missing_ingredients)
        return (1 - INGREDIENT_FIT_WEIGHT) * relevance + INGREDIENT_FIT_WEIGHT * fit

    rescored = [hit.model_copy(update={"score": round(blended(hit), 4)}) for hit in hits]
    return sorted(rescored, key=lambda hit: hit.score, reverse=True)
