"""
Retrieval evaluation for the recipe RAG pipeline.

Measures, per pipeline config (e.g. vector_only / hybrid / hybrid_rerank):
  - Recall@k, Precision@k, Hit@k, MRR, nDCG@k  (ranking quality vs. labeled relevant recipes)
  - Ingredient coverage@k and missing@k        (ingredient mode only: does the top-k actually use
                                                 what the user has, and how much is missing?)
  - Latency p50 / p95
and breaks every metric down by mode ("name" vs "ingredients") and by query type (exact, typo, local_name,
description, ingredients, filtered: the "type" field of each test case).

Usage (from the AI folder, with the recipes ingested into Qdrant):
  python -m evaluation.retrieval_eval
  python -m evaluation.retrieval_eval --configs vector_only hybrid_rerank --out reports/retrieval.json
"""
from __future__ import annotations

import argparse
import json
import math
import statistics
import time
from collections import defaultdict
from pathlib import Path
from typing import Callable

from ai.rag.ingredients import PANTRY_STAPLES

KS = (1, 3, 5, 10)

# (test_case, config_name) -> ranked list of recipes: [{"id": str, "ingredients": [str, ...]}, ...]
RetrieveFn = Callable[[dict, str], list[dict]]


# ---------------------------------------------------------------- test set
def load_testset(path: str | Path) -> list[dict]:
    """
    One JSON object per line:
      {"id": "q01", "mode": "name", "query": "chicken tikka masala",
       "relevant": {"r_123": 3, "r_456": 1}}
      {"id": "q02", "mode": "ingredients", "query": "",
       "ingredients": ["egg", "spinach", "feta"], "relevant": ["r_789", "r_101"]}
    "relevant" is either a list of recipe ids (all grade 1) or {id: grade 0-3} for graded nDCG.
    """
    cases = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                case = json.loads(line)
                rel = case.get("relevant", {})
                case["relevant"] = {r: 1.0 for r in rel} if isinstance(rel, list) else {k: float(v) for k, v in rel.items()}
                cases.append(case)
    return cases


# ---------------------------------------------------------------- metrics
def recall_at_k(ranked: list[str], relevant: set[str], k: int) -> float:
    return len(set(ranked[:k]) & relevant) / len(relevant) if relevant else 0.0


def precision_at_k(ranked: list[str], relevant: set[str], k: int) -> float:
    return len(set(ranked[:k]) & relevant) / k


def hit_at_k(ranked: list[str], relevant: set[str], k: int) -> float:
    return 1.0 if set(ranked[:k]) & relevant else 0.0


def mrr(ranked: list[str], relevant: set[str]) -> float:
    for i, rid in enumerate(ranked, start=1):
        if rid in relevant:
            return 1.0 / i
    return 0.0


def ndcg_at_k(ranked: list[str], gains: dict[str, float], k: int) -> float:
    dcg = sum((2 ** gains.get(rid, 0.0) - 1) / math.log2(i + 2) for i, rid in enumerate(ranked[:k]))
    ideal = sorted(gains.values(), reverse=True)[:k]
    idcg = sum((2 ** g - 1) / math.log2(i + 2) for i, g in enumerate(ideal))
    return dcg / idcg if idcg > 0 else 0.0


def _norm(s: str) -> str:
    s = s.lower().strip()
    return s[:-1] if s.endswith("s") and not s.endswith("ss") else s


def ingredient_coverage(user_ings: list[str], recipe_ings: list[str]) -> tuple[float, int]:
    """(share of the user's ingredients the recipe uses, number of non-staple ingredients the user lacks)."""
    user = {_norm(i) for i in user_ings}
    recipe = {_norm(i) for i in recipe_ings}

    def has(r: str) -> bool:
        return any(u in r or r in u for u in user)

    used = sum(1 for u in user if any(u in r or r in u for r in recipe))
    missing = sum(1 for r in recipe if not has(r) and r not in PANTRY_STAPLES)
    return (used / len(user) if user else 0.0), missing


# ---------------------------------------------------------------- evaluation
def evaluate_case(case: dict, results: list[dict]) -> dict:
    ranked = [r["id"] for r in results]
    gains = case["relevant"]
    relevant = {rid for rid, g in gains.items() if g > 0}
    row = {"mrr": mrr(ranked, relevant)}
    for k in KS:
        row[f"recall@{k}"] = recall_at_k(ranked, relevant, k)
        row[f"precision@{k}"] = precision_at_k(ranked, relevant, k)
        row[f"hit@{k}"] = hit_at_k(ranked, relevant, k)
        row[f"ndcg@{k}"] = ndcg_at_k(ranked, gains, k)
    if case["mode"] == "ingredients":
        for k in (3, 5):
            cov = [ingredient_coverage(case["ingredients"], r.get("ingredients", [])) for r in results[:k]]
            row[f"coverage@{k}"] = statistics.mean(c for c, _ in cov) if cov else 0.0
            row[f"missing@{k}"] = statistics.mean(m for _, m in cov) if cov else 0.0
    return row


def _mean_rows(rows: list[dict]) -> dict:
    keys = sorted({k for r in rows for k in r})
    return {k: round(statistics.mean(r[k] for r in rows if k in r), 4) for k in keys}


def run(retrieve_fn: RetrieveFn, testset: list[dict], configs: list[str]) -> dict:
    report = {"configs": {}, "n_cases": len(testset)}
    for config in configs:
        per_query, latencies, by_mode, by_type = [], [], defaultdict(list), defaultdict(list)
        for case in testset:
            t0 = time.perf_counter()
            results = retrieve_fn(case, config)
            latencies.append((time.perf_counter() - t0) * 1000)
            row = evaluate_case(case, results)
            by_mode[case["mode"]].append(row)
            by_type[case.get("type", case["mode"])].append(row)
            per_query.append({"id": case["id"], "mode": case["mode"],
                              "retrieved": [r["id"] for r in results[:max(KS)]], **row})
        lat = sorted(latencies)
        report["configs"][config] = {
            "overall": _mean_rows([{k: v for k, v in q.items() if isinstance(v, float)} for q in per_query]),
            "by_mode": {m: _mean_rows(rows) for m, rows in by_mode.items()},
            "by_type": {t: {**_mean_rows(rows), "n": len(rows)} for t, rows in by_type.items()},
            "latency_ms": {"p50": round(lat[len(lat) // 2], 1), "p95": round(lat[int(len(lat) * 0.95) - 1 if len(lat) > 1 else 0], 1)},
            # Worst queries first: these are the ones to read by hand.
            "failures": sorted(per_query, key=lambda q: (q["mrr"], q["recall@10"]))[:10],
        }
    return report


def print_table(report: dict) -> None:
    cols = ["recall@5", "recall@10", "precision@5", "mrr", "ndcg@10", "coverage@5", "missing@5"]
    print(f"\n{'config':<18}" + "".join(f"{c:>13}" for c in cols) + f"{'p95 ms':>10}")
    for name, res in report["configs"].items():
        o = res["overall"]
        print(f"{name:<18}" + "".join(f"{o.get(c, float('nan')):>13.3f}" for c in cols)
              + f"{res['latency_ms']['p95']:>10.1f}")
    print()


def save_report(report: dict, out: str | Path, mongo_db=None) -> None:
    report["created_at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_text(json.dumps(report, indent=2), encoding="utf-8")
    if mongo_db is not None:  # optional: keep a history of runs to compare over time
        mongo_db["eval_runs"].insert_one({"type": "retrieval", **report})


# ---------------------------------------------------------------- wiring
def build_retrieve_fn(runtime=None) -> RetrieveFn:
    """Runs the real RAGPipeline.retrieve() for each config (needs Qdrant with the recipes ingested)."""
    from ai.rag.pipeline import RetrievalConfig
    from evaluation.runtime import EvalRuntime, case_to_query

    runtime = runtime or EvalRuntime()

    def fn(case: dict, config: str) -> list[dict]:
        hits = runtime.run(runtime.c.pipeline.retrieve(case_to_query(case), RetrievalConfig(config), top_k=max(KS)))
        return [{"id": hit.id, "ingredients": hit.ingredients_normalized} for hit in hits]
    return fn


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--testset", default="evaluation/testset.jsonl")
    p.add_argument("--configs", nargs="+", default=["vector_only", "hybrid", "hybrid_rerank"])
    p.add_argument("--out", default="reports/retrieval_eval.json")
    a = p.parse_args()
    rep = run(build_retrieve_fn(), load_testset(a.testset), a.configs)
    print_table(rep)
    save_report(rep, a.out)
    print(f"Report written to {a.out}")
