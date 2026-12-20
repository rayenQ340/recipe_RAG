"""
Generation evaluation for the recipe RAG pipeline.

Two layers:
  1. Deterministic checks (free, fast, run on every answer):
       schema_valid       - the generator returned the JSON fields we require
       citation_valid     - source_recipe_ids are non-empty and all come from the retrieved context
       markers_valid      - the answer has [n] citation markers, all pointing to a context recipe
       ingredient_grounded- share of ingredients in the answer that appear in the cited recipes
       uses_user_ings     - (ingredients mode) the answer uses at least one of the user's ingredients
       missing_honest     - (ingredients mode) every non-staple ingredient the user lacks is listed as missing
       expected_hit       - the answer cites at least one labeled relevant recipe (if labels exist)
  2. LLM-as-a-judge (ai.rag.judge.RecipeJudge, second Groq key), 1-5 scores with reasons:
       faithfulness, relevance, constraint_adherence, completeness
     plus judge calibration against human scores (exact / within-1 agreement, Spearman).

Usage:
  python -m evaluation.generation_eval \
      --testset evaluation/testset.jsonl --out reports/generation.json
"""
from __future__ import annotations

import argparse
import json
import re
import statistics
import time
from pathlib import Path
from typing import Callable

from evaluation.retrieval_eval import PANTRY_STAPLES, _norm, load_testset

REQUIRED_FIELDS = ("recipe_name", "source_recipe_ids", "ingredients_used", "missing_ingredients", "steps")
JUDGE_CRITERIA = ("faithfulness", "relevance", "constraint_adherence", "completeness")

# case -> {"answer": <generator JSON dict>, "contexts": [{"id", "title", "ingredients", "steps"}, ...]}
GenerateFn = Callable[[dict], dict]


# ---------------------------------------------------------------- deterministic checks
def _matches(a: str, b: str) -> bool:
    a, b = _norm(a), _norm(b)
    return a in b or b in a


def deterministic_checks(case: dict, answer: dict, contexts: list[dict]) -> dict:
    checks: dict[str, float | bool | None] = {}
    checks["schema_valid"] = all(f in answer for f in REQUIRED_FIELDS)
    if answer.get("no_match"):  # the generator is allowed to say nothing fits
        checks["no_match"] = True
        return checks

    ctx_ids = {c["id"] for c in contexts}
    cited = list(answer.get("source_recipe_ids", []))
    checks["citation_valid"] = bool(cited) and all(c in ctx_ids for c in cited)

    texts = [answer.get("summary", ""), *answer.get("steps", []), *answer.get("ingredients_used", [])]
    markers = [int(n) for t in texts for n in re.findall(r"\[(\d{1,2})\]", t)]
    checks["markers_valid"] = bool(markers) and all(1 <= n <= len(contexts) for n in markers)

    cited_ings = [i for c in contexts if c["id"] in cited for i in c.get("ingredients", [])]
    used = answer.get("ingredients_used", [])
    checks["ingredient_grounded"] = (
        sum(any(_matches(u, ci) for ci in cited_ings) for u in used) / len(used) if used else 0.0
    )

    if case["mode"] == "ingredients":
        user = case.get("ingredients", [])
        checks["uses_user_ings"] = any(_matches(u, x) for u in used for x in user)
        missing = answer.get("missing_ingredients", [])
        lacking = [u for u in used
                   if not any(_matches(u, x) for x in user) and _norm(u) not in PANTRY_STAPLES]
        checks["missing_honest"] = all(any(_matches(l, m) for m in missing) for l in lacking)

    relevant = {rid for rid, g in case.get("relevant", {}).items() if g > 0}
    checks["expected_hit"] = bool(set(cited) & relevant) if relevant else None
    return checks


# ---------------------------------------------------------------- LLM judge
class AppJudge:
    """Uses the app's RecipeJudge (second Groq key), so offline and online judging share one prompt."""

    def __init__(self, runtime):
        self._runtime = runtime

    def judge(self, case: dict, answer: dict, contexts: list[dict]) -> dict:
        from ai.schemas import RecipeHit
        from ai.schemas import GeneratedAnswer
        from evaluation.runtime import case_to_query
        try:
            scores = self._runtime.run(self._runtime.c.judge.evaluate(
                case_to_query(case), GeneratedAnswer.model_validate(answer),
                [RecipeHit.model_validate(c) for c in contexts]))
            return scores.model_dump()
        except Exception as exc:  # keep evaluating the other cases
            return {"error": str(exc)}


# ---------------------------------------------------------------- judge calibration
def _ranks(xs: list[float]) -> list[float]:
    order = sorted(range(len(xs)), key=lambda i: xs[i])
    ranks = [0.0] * len(xs)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and xs[order[j + 1]] == xs[order[i]]:
            j += 1
        for k in range(i, j + 1):
            ranks[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return ranks


def spearman(a: list[float], b: list[float]) -> float | None:
    if len(a) < 3:
        return None
    ra, rb = _ranks(a), _ranks(b)
    ma, mb = statistics.mean(ra), statistics.mean(rb)
    num = sum((x - ma) * (y - mb) for x, y in zip(ra, rb))
    den = (sum((x - ma) ** 2 for x in ra) * sum((y - mb) ** 2 for y in rb)) ** 0.5
    return round(num / den, 4) if den else None


def judge_agreement(rows: list[dict]) -> dict:
    """Compare judge scores with human_scores on the cases you hand-labeled."""
    out = {}
    for c in JUDGE_CRITERIA:
        pairs = [(r["judge"][c], r["human_scores"][c]) for r in rows
                 if r.get("human_scores", {}).get(c) is not None and c in r.get("judge", {})]
        if not pairs:
            continue
        j, h = [p[0] for p in pairs], [p[1] for p in pairs]
        out[c] = {"n": len(pairs),
                  "exact": round(sum(x == y for x, y in pairs) / len(pairs), 4),
                  "within_1": round(sum(abs(x - y) <= 1 for x, y in pairs) / len(pairs), 4),
                  "spearman": spearman(j, h),
                  "judge_mean_minus_human_mean": round(statistics.mean(j) - statistics.mean(h), 3)}
    return out


# ---------------------------------------------------------------- run
def run(generate_fn: GenerateFn, testset: list[dict], judge: "AppJudge | None") -> dict:
    rows = []
    for case in testset:
        t0 = time.perf_counter()
        gen = generate_fn(case)
        latency = (time.perf_counter() - t0) * 1000
        answer, contexts = gen["answer"], gen["contexts"]
        row = {"id": case["id"], "mode": case["mode"], "latency_ms": round(latency, 1),
               "checks": deterministic_checks(case, answer, contexts), "answer": answer,
               "generations": gen.get("generations", 1),
               "contexts": [{k: c.get(k) for k in ("id", "title", "ingredients", "steps")} for c in contexts]}
        if judge is not None:
            row["judge"] = judge.judge(case, answer, contexts)
        if "human_scores" in case:
            row["human_scores"] = case["human_scores"]
        rows.append(row)

    def rate(key: str) -> float | None:
        vals = [r["checks"][key] for r in rows if r["checks"].get(key) is not None]
        return round(statistics.mean(float(v) for v in vals), 4) if vals else None

    summary = {k: rate(k) for k in ("schema_valid", "citation_valid", "markers_valid", "ingredient_grounded",
                                    "uses_user_ings", "missing_honest", "expected_hit", "no_match")}
    summary["retry_rate"] = round(statistics.mean(r["generations"] > 1 for r in rows), 4) if rows else None
    judged = [r for r in rows if "judge" in r and "error" not in r["judge"]]
    if judged:
        summary["judge"] = {c: round(statistics.mean(r["judge"][c] for r in judged), 3) for c in JUDGE_CRITERIA}
        summary["judge"]["n"] = len(judged)
        summary["judge"]["errors"] = len([r for r in rows if "error" in r.get("judge", {})])
    lat = sorted(r["latency_ms"] for r in rows)
    summary["latency_ms_p50"] = lat[len(lat) // 2] if lat else None

    def badness(r: dict) -> float:
        j = r.get("judge", {})
        return sum(j.get(c, 5) for c in JUDGE_CRITERIA) + 5 * (not r["checks"].get("citation_valid", True))

    return {"n_cases": len(rows), "summary": summary, "judge_agreement": judge_agreement(rows),
            "worst": sorted(rows, key=badness)[:10], "rows": rows}


def print_summary(report: dict) -> None:
    s = report["summary"]
    print("\nDeterministic checks (rate over applicable cases)")
    for k in ("schema_valid", "citation_valid", "markers_valid", "ingredient_grounded", "uses_user_ings",
              "missing_honest", "expected_hit"):
        if s.get(k) is not None:
            print(f"  {k:<22}{s[k]:.3f}")
    if "judge" in s:
        print(f"\nLLM judge, mean 1-5 (n={s['judge']['n']}, errors={s['judge']['errors']})")
        for c in JUDGE_CRITERIA:
            print(f"  {c:<22}{s['judge'][c]:.2f}")
    if report["judge_agreement"]:
        print("\nJudge vs human")
        for c, a in report["judge_agreement"].items():
            print(f"  {c:<22}n={a['n']}  exact={a['exact']:.2f}  within1={a['within_1']:.2f}  spearman={a['spearman']}")
    print()


def build_generate_fn(runtime, allow_retry: bool = True) -> GenerateFn:
    """Runs the real RAGPipeline.answer() (the LangGraph graph: retrieval + rerank + Groq generator + check)."""
    from evaluation.runtime import case_to_query

    def fn(case: dict) -> dict:
        out = runtime.run(runtime.c.pipeline.answer(case_to_query(case), allow_retry=allow_retry))
        return {"answer": out.answer.model_dump(), "contexts": [hit.model_dump() for hit in out.hits],
                "generations": out.generations}
    return fn


if __name__ == "__main__":
    from evaluation.runtime import EvalRuntime

    p = argparse.ArgumentParser()
    p.add_argument("--testset", default="evaluation/testset.jsonl")
    p.add_argument("--out", default="reports/generation_eval.json")
    p.add_argument("--no-judge", action="store_true", help="deterministic checks only (no judge calls)")
    a = p.parse_args()
    rt = EvalRuntime()
    rep = run(build_generate_fn(rt), load_testset(a.testset), None if a.no_judge else AppJudge(rt))
    print_summary(rep)
    rep["created_at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(rep, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    print(f"Report written to {a.out}")
