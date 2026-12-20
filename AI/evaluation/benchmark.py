"""
Benchmark for the report: compares the pipeline's variants on the labeled test set and writes
tables (Markdown) and charts (PNG) ready to paste into the technical report.

  1. Retrieval   vector_only vs hybrid vs hybrid_rerank, on every test case
                 (Recall@5, MRR, nDCG@10, Hit@1, coverage for ingredient queries), overall and per query type
  2. Generation  the LangGraph pipeline with its check/retry step vs without it, on the first N cases
                 (deterministic checks + LLM-judge scores)

Usage (from the AI folder; Qdrant running with the recipes ingested, Groq keys in AI/.env):
  python -m evaluation.benchmark                         # everything; generation on 20 cases, with the judge
  python -m evaluation.benchmark --skip-generation       # retrieval only: free, no Groq call
  python -m evaluation.benchmark --gen-cases 54 --no-judge
  python -m evaluation.benchmark --gen-cases 10 --ragas  # + Ragas scores (about 10 calls per answer and variant)

Groq cost of the generation part: about 2 generator calls + 1 judge call per case and variant
(20 cases = about 120 calls). The free tier allows a limited number of tokens per day: start small.

Output: reports/benchmark/report.md, results.json and *.png
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from evaluation.charts import grouped_bars
from evaluation.generation_eval import JUDGE_CRITERIA, GenerateFn
from evaluation.generation_eval import run as run_generation
from evaluation.retrieval_eval import RetrieveFn, load_testset
from evaluation.retrieval_eval import run as run_retrieval

CONFIGS = ["vector_only", "hybrid", "hybrid_rerank"]
CONFIG_NAMES = {"vector_only": "Vector only", "hybrid": "Hybrid (RRF)", "hybrid_rerank": "Hybrid + rerank"}
RETRIEVAL_METRICS = [("hit@1", "Hit@1"), ("recall@5", "Recall@5"), ("mrr", "MRR"), ("ndcg@10", "nDCG@10")]
TYPE_ORDER = ["exact", "local_name", "typo", "description", "ingredients", "filtered"]
TYPE_NAMES = {"exact": "Exact name", "local_name": "Tunisian name", "typo": "Typo", "description": "Description",
              "ingredients": "Ingredients", "filtered": "With filters"}
GEN_VARIANTS = {"with_check": "With check + retry", "without_check": "Without check"}
GEN_CHECKS = [("schema_valid", "Valid JSON"), ("citation_valid", "Valid sources"),
              ("markers_valid", "Valid [n] citations"), ("expected_hit", "Cites a right recipe"),
              ("uses_user_ings", "Uses your ingredients")]


# ---------------------------------------------------------------- runs
def benchmark_retrieval(retrieve_fn: RetrieveFn, testset: list[dict]) -> dict:
    return run_retrieval(retrieve_fn, testset, CONFIGS)


def benchmark_generation(generate_fns: dict[str, GenerateFn], testset: list[dict], judge) -> dict:
    """generate_fns: variant name -> function (with_check / without_check)."""
    return {variant: run_generation(fn, testset, judge) for variant, fn in generate_fns.items()}


# ---------------------------------------------------------------- report
def _fmt(value) -> str:
    return "n/a" if value is None else f"{value:.3f}" if isinstance(value, float) else str(value)


def _table(header: list[str], rows: list[list]) -> str:
    lines = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    lines += ["| " + " | ".join(_fmt(v) for v in row) + " |" for row in rows]
    return "\n".join(lines)


def retrieval_section(report: dict, out: Path) -> str:
    configs = report["configs"]
    overall_cols = ["hit@1", "recall@5", "recall@10", "mrr", "ndcg@10", "coverage@5", "missing@5"]
    overall = _table(["Configuration", *overall_cols, "p95 latency (ms)"],
                     [[CONFIG_NAMES[c], *[configs[c]["overall"].get(k) for k in overall_cols],
                       configs[c]["latency_ms"]["p95"]] for c in CONFIGS])
    types = [t for t in TYPE_ORDER if t in configs[CONFIGS[0]]["by_type"]]
    per_type = _table(["Query type", "n", *[f"MRR {CONFIG_NAMES[c]}" for c in CONFIGS]],
                      [[TYPE_NAMES.get(t, t), configs[CONFIGS[0]]["by_type"][t]["n"],
                        *[configs[c]["by_type"][t]["mrr"] for c in CONFIGS]] for t in types])

    grouped_bars([label for _, label in RETRIEVAL_METRICS],
                 {CONFIG_NAMES[c]: [configs[c]["overall"].get(k) for k, _ in RETRIEVAL_METRICS] for c in CONFIGS},
                 "Retrieval quality by configuration", "Score (0 to 1)", 1.0, out / "retrieval_overall.png",
                 subtitle=f"{report['n_cases']} labeled queries, higher is better")
    grouped_bars([TYPE_NAMES.get(t, t) for t in types],
                 {CONFIG_NAMES[c]: [configs[c]["by_type"][t]["mrr"] for t in types] for c in CONFIGS},
                 "Mean reciprocal rank by query type", "MRR (0 to 1)", 1.0, out / "retrieval_by_type.png",
                 subtitle="1.0 = the right recipe always ranked first")

    worst = configs["hybrid_rerank"]["failures"][:5]
    worst_rows = [[q["id"], q["mode"], q["mrr"], ", ".join(q["retrieved"][:3])] for q in worst]
    return "\n\n".join([
        "## 1. Retrieval", f"{report['n_cases']} labeled queries. Each configuration adds one component to the "
        "previous one: keyword search fused with Reciprocal Rank Fusion, then cross-encoder reranking.",
        overall, "![Retrieval quality by configuration](retrieval_overall.png)",
        "### By query type", per_type, "![MRR by query type](retrieval_by_type.png)",
        "### Hardest queries (Hybrid + rerank)", "Read these by hand: they show where retrieval still fails.",
        _table(["Query", "Mode", "MRR", "Top 3 retrieved"], worst_rows)])


def generation_section(reports: dict, out: Path) -> str:
    variants = list(reports)
    checks = _table(["Check", *[GEN_VARIANTS.get(v, v) for v in variants]],
                    [[label, *[reports[v]["summary"].get(k) for v in variants]] for k, label in GEN_CHECKS]
                    + [["Answers retried by the check step", *[reports[v]["summary"].get("retry_rate")
                                                                for v in variants]],
                       ["\"No match\" answers", *[reports[v]["summary"].get("no_match") for v in variants]],
                       ["Median latency (ms)", *[reports[v]["summary"].get("latency_ms_p50") for v in variants]]])
    grouped_bars([label for _, label in GEN_CHECKS],
                 {GEN_VARIANTS.get(v, v): [reports[v]["summary"].get(k) for k, _ in GEN_CHECKS] for v in variants},
                 "Generation checks: with and without the LangGraph check step", "Share of answers passing",
                 1.0, out / "generation_checks.png", subtitle=f"{reports[variants[0]]['n_cases']} test queries")
    parts = ["## 2. Generation",
             "The same retrieval (Hybrid + rerank), then the generator. *With check + retry*: the LangGraph "
             "check node sends a wrong \"no match\" or invalid citations back to the generator once.", checks,
             "![Generation checks](generation_checks.png)"]

    judged = [v for v in variants if "judge" in reports[v]["summary"]]
    if judged:
        parts += ["### LLM-as-a-judge scores (1 to 5)",
                  _table(["Criterion", *[GEN_VARIANTS.get(v, v) for v in judged]],
                         [[c.replace("_", " "), *[reports[v]["summary"]["judge"][c] for v in judged]]
                          for c in JUDGE_CRITERIA])]
        grouped_bars([c.replace("_", " ").capitalize() for c in JUDGE_CRITERIA],
                     {GEN_VARIANTS.get(v, v): [reports[v]["summary"]["judge"][c] for c in JUDGE_CRITERIA]
                      for v in judged},
                     "LLM-as-a-judge scores", "Mean score (1 to 5)", 5.0, out / "judge_scores.png")
        parts.append("![Judge scores](judge_scores.png)")
        agreement = reports[judged[0]].get("judge_agreement")
        if agreement:
            parts += ["### Judge vs human scores",
                      _table(["Criterion", "n", "exact", "within 1", "Spearman"],
                             [[c, a["n"], a["exact"], a["within_1"], a["spearman"]] for c, a in agreement.items()])]
    return "\n\n".join(parts)


RAGAS_NAMES = {"faithfulness": "Faithfulness", "answer_relevancy": "Answer relevancy",
               "context_precision": "Context precision", "id_context_precision": "ID context precision",
               "id_context_recall": "ID context recall"}


def ragas_section(ragas: dict, out: Path) -> str:
    """ragas: variant name -> report from ragas_eval.score_rows."""
    variants = list(ragas)
    metrics = list(ragas[variants[0]]["summary"])
    table = _table(["Ragas metric (0 to 1)", *[GEN_VARIANTS.get(v, v) for v in variants], "Answers scored"],
                   [[RAGAS_NAMES.get(m, m), *[ragas[v]["summary"][m] for v in variants],
                     ragas[variants[0]]["scored"][m]] for m in metrics])
    grouped_bars([RAGAS_NAMES.get(m, m) for m in metrics],
                 {GEN_VARIANTS.get(v, v): [ragas[v]["summary"][m] for m in metrics] for v in variants},
                 "Ragas scores", "Score (0 to 1)", 1.0, out / "ragas_scores.png",
                 subtitle=f"{ragas[variants[0]]['n_cases']} test queries, higher is better")
    return "\n\n".join([
        "## 3. Ragas", "The same answers, scored with the Ragas library: *faithfulness* (share of the answer's "
        "claims supported by the retrieved recipes), *answer relevancy* (questions the answer fits, compared with "
        "the real one by embeddings), *context precision* (are the useful recipes ranked first?). The ID-based "
        "metrics use the labeled recipe ids and no LLM. \"No match\" answers are not scored.",
        table, "![Ragas scores](ragas_scores.png)"])


def write_report(retrieval: dict | None, generation: dict | None, out: Path, meta: dict,
                 ragas: dict | None = None) -> Path:
    out.mkdir(parents=True, exist_ok=True)
    sections = [f"# Benchmark\n\nRun on {meta['created_at']}. Models: {meta.get('models', 'n/a')}."]
    if retrieval:
        sections.append(retrieval_section(retrieval, out))
    if generation:
        sections.append(generation_section(generation, out))
    if ragas:
        sections.append(ragas_section(ragas, out))
    (out / "report.md").write_text("\n\n".join(sections) + "\n", encoding="utf-8")
    slim = {k: {kk: vv for kk, vv in v.items() if kk != "rows"} for k, v in (generation or {}).items()}
    ragas_slim = {k: {kk: vv for kk, vv in v.items() if kk != "rows"} for k, v in (ragas or {}).items()}
    (out / "results.json").write_text(json.dumps({"meta": meta, "retrieval": retrieval, "generation": slim,
                                                  "ragas": ragas_slim},
                                                 indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    return out / "report.md"


# ---------------------------------------------------------------- command line
def main() -> None:
    from evaluation.generation_eval import AppJudge, build_generate_fn
    from evaluation.retrieval_eval import build_retrieve_fn
    from evaluation.runtime import EvalRuntime

    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--testset", default="evaluation/testset.jsonl")
    p.add_argument("--out", default="reports/benchmark")
    p.add_argument("--skip-generation", action="store_true", help="retrieval only (no Groq call)")
    p.add_argument("--gen-cases", type=int, default=20, help="test cases used for the generation part")
    p.add_argument("--no-judge", action="store_true", help="deterministic checks only (no judge calls)")
    p.add_argument("--ragas", action="store_true", help="also score the answers with Ragas (needs the generation part)")
    a = p.parse_args()
    if a.ragas and a.skip_generation:
        p.error("--ragas scores the generated answers: remove --skip-generation")

    runtime = EvalRuntime()
    testset = load_testset(a.testset)
    s = runtime.c.settings
    meta = {"created_at": time.strftime("%Y-%m-%d %H:%M"), "testset": a.testset,
            "models": f"embeddings {s.embedding_model}, reranker {s.reranker_model}, "
                      f"generator {s.generator_model}, judge {s.judge_model}"}

    print(f"Retrieval: {len(testset)} queries x {len(CONFIGS)} configurations")
    retrieval = benchmark_retrieval(build_retrieve_fn(runtime), testset)
    generation = None
    if not a.skip_generation:
        cases = testset[: a.gen_cases]
        print(f"Generation: {len(cases)} queries x {len(GEN_VARIANTS)} variants (Groq calls)")
        generation = benchmark_generation(
            {"with_check": build_generate_fn(runtime, allow_retry=True),
             "without_check": build_generate_fn(runtime, allow_retry=False)},
            cases, None if a.no_judge else AppJudge(runtime))
    ragas = None
    if a.ragas:
        from evaluation.ragas_eval import RagasEmbeddings, RagasScorer, build_ragas_llm, score_rows
        print(f"Ragas: scoring the answers with {s.ragas_model}")
        scorer = RagasScorer(build_ragas_llm(s.groq_judge_api_key, s.ragas_model), RagasEmbeddings(runtime.c.embedder))
        by_id = {c["id"]: c for c in cases}
        ragas = {variant: score_rows(report["rows"], by_id, scorer) for variant, report in generation.items()}
        meta["models"] += f", Ragas {s.ragas_model}"
    path = write_report(retrieval, generation, Path(a.out), meta, ragas)
    print(f"Report: {path} (charts next to it)")


if __name__ == "__main__":
    main()
