# Evaluation and benchmark

Code: `AI/evaluation/`. Everything runs against the real pipeline and the recipes in Qdrant.

## Test set

`AI/evaluation/testset.jsonl`: 54 queries, labeled by hand. Each line gives the query and its relevant
recipes with a grade (3 = the recipe asked for, 1 or 2 = an acceptable alternative), used for graded nDCG.

| Type | n | Example |
|---|---|---|
| `exact` | 7 | "stuffed squid" |
| `local_name` | 10 | "kabkabou", "chorba frik" |
| `typo` | 7 | "makroud", "mhalabia", "fricase" |
| `description` | 10 | "creamy milk pudding", "hot sauce made from dried chilies" |
| `ingredients` | 14 | ["sardines", "garlic", "lemon"] |
| `filtered` | 6 | "soup" with `max_time_minutes: 60`; ["chickpeas", "harissa", "cumin"] with `vegetarian: true` |

A test (`tests/test_benchmark.py`) checks that every label exists, and the labels were checked against the
data: relevant recipes match the case's filters, and ingredient cases share ingredients with them.
`q15` also carries human scores, used to measure how well the judge agrees with a person.

## Metrics

**Retrieval** (`retrieval_eval.py`), at k = 1, 3, 5, 10:

- **Hit@k**: is at least one relevant recipe in the top k?
- **Recall@k**: share of the relevant recipes found in the top k.
- **Precision@k**: share of the top k that is relevant.
- **MRR**: 1 / rank of the first relevant recipe (1.0 = always first).
- **nDCG@k**: ranking quality using the grades.
- **coverage@k / missing@k** (ingredient queries): share of the user's ingredients the top recipes use, and
  how many non-pantry ingredients the user lacks.
- Latency p50 / p95. Everything is broken down by mode and by query type.

**Generation** (`generation_eval.py`):

- Deterministic checks: valid JSON, sources from the context, valid `[n]` citations, ingredients grounded in
  the cited recipes, uses the user's ingredients, lists what is missing, cites a labeled relevant recipe;
  retry rate of the check step.
- LLM-as-a-judge scores (1 to 5): faithfulness, relevance, constraint adherence, completeness.
- Judge vs human agreement on the cases with `human_scores`: exact, within 1 point, Spearman.

## Ragas

`AI/evaluation/ragas_eval.py` scores the same answers with [Ragas](https://docs.ragas.io), the standard
open-source library for RAG evaluation. It gives a second, independent view next to our own metrics and judge:
Ragas splits an answer into individual claims and checks each one, where our judge gives one overall grade
per criterion.

| Metric (0 to 1) | How Ragas computes it | Needs |
|---|---|---|
| `faithfulness` | The LLM splits the answer into claims, then decides for each one whether the retrieved recipes support it. Score = supported claims / all claims | LLM |
| `answer_relevancy` | The LLM writes 3 questions the answer would fit; Ragas embeds them and the real question, and averages the cosine similarities. A vague, noncommittal answer gets 0 | LLM + embeddings (our BGE model) |
| `context_precision` | For each retrieved recipe, in rank order, the LLM says whether it was useful for the answer. Score = average precision: high when the useful recipes come first | LLM |
| `id_context_precision` | Share of the retrieved recipes that are labeled relevant in the test set | labels only |
| `id_context_recall` | Share of the labeled relevant recipes that were retrieved | labels only |

Install it in two steps (Ragas lists a dependency, scikit-network, that it only needs for test-set generation
and that can't be installed on Python 3.14 for Windows without C++ build tools):

```powershell
cd AI
pip install --no-deps "ragas>=0.4,<0.5"
pip install -r requirements-eval.txt
```

```powershell
cd AI
python -m evaluation.ragas_eval --cases 10            # 10 answers, about 10 Groq calls each
python -m evaluation.ragas_eval --cases 54 --no-llm   # ID-based metrics only: free
python -m evaluation.benchmark --gen-cases 10 --ragas # adds a "Ragas" section and chart to the report
```

- Ragas runs on Groq through its OpenAI-compatible API, with the **judge key** and `RAGAS_MODEL`
  (default `openai/gpt-oss-20b`, which has its own daily token limit, separate from the generator's).
- Ragas' usage analytics are turned off (`RAGAS_DO_NOT_TRACK`).
- "No match" answers have no claims, so their LLM metrics are left empty and not counted in the means.
- Ragas faithfulness and our judge's faithfulness should broadly agree. When they don't, read that answer: it
  shows a weakness of one of the two evaluators, which is worth a paragraph in the report.

## The benchmark

```powershell
cd AI
python -m evaluation.benchmark --skip-generation          # retrieval only: free, about a minute
python -m evaluation.benchmark --gen-cases 20             # + generation, with and without the check step, judged
python -m evaluation.benchmark --out ..\docs\benchmark    # keep the results in the repository (reports/ is ignored)
```

It compares:

1. **Retrieval**: `vector_only` (semantic search alone), `hybrid` (+ keyword search, fused with RRF) and
   `hybrid_rerank` (+ cross-encoder). Each adds one component, so the difference between two rows is what
   that component brings.
2. **Generation**: the LangGraph pipeline with its check/retry step, and without it.

It writes `report.md` (tables, the hardest queries), `results.json`, and charts: `retrieval_overall.png`,
`retrieval_by_type.png`, `generation_checks.png`, `judge_scores.png`, and with `--ragas`, `ragas_scores.png`.

**Groq cost:** the generation part makes about 2 generator calls and 1 judge call per case and variant
(20 cases: about 120 calls). The free tier limits tokens per day per model; start with 10 to 20 cases, and use
`--no-judge` to save the judge key.

## Reading the results

- Compare rows, not absolute values: 54 queries on 82 recipes is a small benchmark, so differences of a few
  hundredths are noise.
- The per-type table shows *why* a component helps: the keyword retriever matters most for Tunisian names and
  typos (the embedding model has not seen "kabkabou"), the vector retriever for descriptions.
- Open the hardest queries listed in the report and read what was retrieved: they are the best material for
  the report's error analysis.
- The judge is itself a model: report its agreement with human scores, and add `human_scores` to more cases
  (score a few answers yourself) to make that number meaningful.
