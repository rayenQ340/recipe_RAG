# Benchmark

Run on 2026-12-21 00:08. Models: embeddings BAAI/bge-small-en-v1.5, reranker cross-encoder/ms-marco-MiniLM-L-6-v2, generator openai/gpt-oss-120b, judge qwen/qwen3.8-27b, Ragas openai/gpt-oss-20b.

## 1. Retrieval

54 labeled queries. Each configuration adds one component to the previous one: keyword search fused with Reciprocal Rank Fusion, then cross-encoder reranking.

| Configuration | hit@1 | recall@5 | recall@10 | mrr | ndcg@10 | coverage@5 | missing@5 | p95 latency (ms) |
|---|---|---|---|---|---|---|---|---|
| Vector only | 0.944 | 0.932 | 0.972 | 0.967 | 0.940 | 0.618 | 6.917 | 116.700 |
| Hybrid (RRF) | 0.907 | 0.929 | 0.972 | 0.944 | 0.934 | 0.730 | 6.092 | 101.600 |
| Hybrid + rerank | 1.000 | 0.954 | 0.986 | 1.000 | 0.976 | 0.753 | 6.729 | 2635.700 |

![Retrieval quality by configuration](retrieval_overall.png)

### By query type

| Query type | n | MRR Vector only | MRR Hybrid (RRF) | MRR Hybrid + rerank |
|---|---|---|---|---|
| Exact name | 7 | 1.000 | 1.000 | 1.000 |
| Tunisian name | 10 | 1.000 | 1.000 | 1.000 |
| Typo | 7 | 0.886 | 1.000 | 1.000 |
| Description | 10 | 1.000 | 0.745 | 1.000 |
| Ingredients | 14 | 0.929 | 0.964 | 1.000 |
| With filters | 6 | 1.000 | 1.000 | 1.000 |

![MRR by query type](retrieval_by_type.png)

### Hardest queries (Hybrid + rerank)

Read these by hand: they show where retrieval still fails.

| Query | Mode | MRR | Top 3 retrieved |
|---|---|---|---|
| q43 | ingredients | 1.000 | spicy_tunisian_food_045, spicy_tunisian_food_038, spicy_tunisian_food_043 |
| q52 | name | 1.000 | tn_004, spicy_tunisian_food_009, tn_019 |
| q01 | name | 1.000 | tn_021, tn_012, tn_025 |
| q02 | name | 1.000 | tn_010, tn_026, tn_030 |
| q03 | name | 1.000 | tn_009, spicy_tunisian_food_040, spicy_tunisian_food_044 |

## 2. Generation

The same retrieval (Hybrid + rerank), then the generator. *With check + retry*: the LangGraph check node sends a wrong "no match" or invalid citations back to the generator once.

| Check | With check + retry | Without check |
|---|---|---|
| Valid JSON | 1.000 | 1.000 |
| Valid sources | 1.000 | 1.000 |
| Valid [n] citations | 1.000 | 1.000 |
| Cites a right recipe | 1.000 | 1.000 |
| Uses your ingredients | n/a | n/a |
| Answers retried by the check step | 0 | 0 |
| "No match" answers | n/a | n/a |
| Median latency (ms) | 1796.800 | 2025.900 |

![Generation checks](generation_checks.png)

### LLM-as-a-judge scores (1 to 5)

| Criterion | With check + retry | Without check |
|---|---|---|
| faithfulness | 4.900 | 5 |
| relevance | 5 | 5 |
| constraint adherence | 5 | 5 |
| completeness | 4.900 | 4.714 |

![Judge scores](judge_scores.png)

## 3. Ragas

The same answers, scored with the Ragas library: *faithfulness* (share of the answer's claims supported by the retrieved recipes), *answer relevancy* (questions the answer fits, compared with the real one by embeddings), *context precision* (are the useful recipes ranked first?). The ID-based metrics use the labeled recipe ids and no LLM. "No match" answers are not scored.

| Ragas metric (0 to 1) | With check + retry | Without check | Answers scored |
|---|---|---|---|
| Faithfulness | 1.000 | n/a | 3 |
| Answer relevancy | 0.761 | n/a | 3 |
| Context precision | 1.000 | n/a | 2 |
| ID context precision | 0.220 | 0.220 | 10 |
| ID context recall | 0.950 | 0.950 | 10 |

![Ragas scores](ragas_scores.png)
