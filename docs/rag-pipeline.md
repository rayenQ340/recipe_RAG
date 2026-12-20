# The RAG pipeline

Code: `AI/ai/rag/pipeline.py` (the graph), `AI/ai/rag/` (each step).

## The graph (LangGraph)

The pipeline is a LangGraph `StateGraph`. Each step is a node; conditional edges choose the path.

```mermaid
flowchart TD
    start([start]) --> retrieve
    retrieve -. hybrid_rerank .-> rerank
    retrieve -. "ingredients, no rerank" .-> rank_by_fit
    retrieve -. otherwise .-> select_context
    rerank -. ingredients .-> rank_by_fit
    rerank -. name .-> select_context
    rank_by_fit --> select_context
    select_context -. "retrieval only (evaluation)" .-> done([end])
    select_context -. "nothing found" .-> no_context
    select_context -. otherwise .-> generate
    no_context --> done
    generate --> check
    check -. "problem found, first answer" .-> generate
    check -. "accepted" .-> done
```

The state that flows through the graph (`PipelineState`) holds the query, the configuration, the recipes
(hits), the answer, the number of generations, the note for a retry, and `trace`: the names of the nodes
that ran. The trace is returned with every search and shown on the website ("How this answer was made").

The same graph serves the app and the evaluation: `retrieve()` runs it with `generate=False` and stops after
`select_context`; `RetrievalConfig` (`vector_only`, `hybrid`, `hybrid_rerank`) chooses which retrieval
nodes run; `allow_retry=False` turns the check loop off, so the benchmark can measure what it brings.

## Nodes

| Node | What it does | Code |
|---|---|---|
| `retrieve` | Vector search (BGE embeddings, cosine, in Qdrant) **and** a keyword search, run in parallel, merged with Reciprocal Rank Fusion (k = 60) into about 50 candidates. The keyword search is a typo-tolerant fuzzy match on titles (rapidfuzz) for name searches, and an ingredient-overlap search (Qdrant keyword index on ingredient words) for ingredient searches. Metadata filters apply to both. | `retrievers/`, `fusion.py`, `title_index.py`, `knowledge_base/recipe_store.py` |
| `rerank` | A cross-encoder (`ms-marco-MiniLM-L-6-v2`) rescores each (query, recipe) pair. | `reranker.py` |
| `rank_by_fit` | Ingredient searches: final score = 0.6 × relevance + 0.4 × fit, where fit is how much of the recipe the user can make and how many of their ingredients it uses. | `pipeline.py`, `ingredients.py` |
| `select_context` | Keeps the top 5 recipes for the generator. | `pipeline.py` |
| `no_context` | Nothing retrieved: answers "no match" without calling the LLM, so it cannot invent a recipe. | `pipeline.py` |
| `generate` | A LangChain chain, `ChatPromptTemplate | ChatGroq | output parser`, returns the answer as JSON (recipe, ingredients, steps, missing ingredients, swaps, tips, sources). | `generator.py`, `prompts.py`, `llm.py` |
| `check` | Looks for problems a second try can fix (below). If one is found and it was the first answer, it writes a note and loops back to `generate`. Otherwise it accepts the answer, after removing any citation that still points nowhere. | `pipeline.py`, `citations.py` |

### What the check node catches

1. **A wrong "no match"**: the user listed ingredients, some retrieved recipes use them, but the model
   answered "no match" (it read the request as "only these ingredients"). The note tells it this is a match.
2. **Invalid citations**: a `[n]` number or a recipe id that is not in the context.
3. **No citations at all** in an answer with steps.

At most one retry (`MAX_GENERATIONS = 2`), so a search costs at most two generator calls.

## Prompts

All prompt text is in `AI/ai/rag/prompts.py`, as LangChain `ChatPromptTemplate`s. The context gives each
recipe a number, its id, where it is printed, and for ingredient searches what the user has and still needs:

```
[1] Spicy Lentil Soup
id: spicy_tunisian_food_014 | source: Spicy Tunisian Food, p. 8
Uses the user's: brown lentil, onion, ground cumin, harissa
User still needs: carrot, garlic, tomato paste, lemon
Ingredients:
- ...
Steps:
  1. ...
```

## Citations

The generator must put the recipe's number after the summary, every ingredient and every step:
"Fry the onions in the oil [1]." After the check node, `build_citations()` turns every valid number into a
`Citation` (number, recipe id, title, book, chapter, pages, display text such as
"Tunisian Home Kitchen, Sweets and Pastries, p. 14"). The website turns each `[n]` into a link to that
source, listed under the answer, and each source links to the full recipe.

## LLM as a judge

After the response is sent, a background task asks a second model, from a different family and with a
second Groq key, to score the answer from 1 to 5 on faithfulness (including citations), relevance,
constraint adherence and completeness, with its reasoning first. The website polls `/api/judgements/{id}`
and shows the score. The same judge is used offline by the evaluation, so online and offline scores compare.

## Models

| Role | Default | Setting in `AI/.env` |
|---|---|---|
| Embeddings | `BAAI/bge-small-en-v1.5` (local, 384 dimensions) | `EMBEDDING_MODEL` |
| Reranker | `cross-encoder/ms-marco-MiniLM-L-6-v2` (local) | `RERANKER_MODEL` |
| Generator | `openai/gpt-oss-120b` (Groq, key 1) | `GENERATOR_MODEL` |
| Judge | `qwen/qwen3.8-27b` (Groq, key 2) | `JUDGE_MODEL` |
| Chef agent | `openai/gpt-oss-120b` (Groq, key 1, tool calling) | `AGENT_MODEL` |
| PDF extraction | `openai/gpt-oss-20b` (Groq, key 1) | `EXTRACTION_MODEL` |
