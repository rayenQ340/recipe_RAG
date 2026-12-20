"""
Ragas evaluation: scores the RAG pipeline with the Ragas library (https://docs.ragas.io), as a second,
standard view next to our own retrieval metrics and LLM judge.

Metrics (every score is between 0 and 1, higher is better):

  With an LLM (Ragas prompts, run on Groq with the judge key):
    faithfulness        share of the answer's claims that the retrieved recipes support
                        (the LLM splits the answer into claims, then checks each one against the recipes)
    answer_relevancy    does the answer address the question? The LLM writes questions the answer would
                        fit; their embeddings are compared with the real question (cosine similarity)
    context_precision   are the recipes that helped the answer ranked first? (one verdict per recipe,
                        then average precision over the ranking; no reference answer needed)

  Without an LLM (from the recipe ids labeled in testset.jsonl):
    id_context_precision  share of the retrieved recipes that are labeled relevant
    id_context_recall     share of the labeled relevant recipes that were retrieved

"No match" answers have no claims to check: their LLM metrics are left empty (n/a).

Usage (from the AI folder; Qdrant running, Groq keys in AI/.env):
  python -m evaluation.ragas_eval --cases 10        # about 10 Groq calls per case (2 + 3 + 1 per recipe)
  python -m evaluation.ragas_eval --cases 54 --no-llm   # ID-based metrics only: search only, free

Note on id_context_precision: 5 recipes are always retrieved, but most test questions have only 1 or 2
relevant recipes, so even perfect retrieval scores well below 1 (0.319 on our test set).
  python -m evaluation.benchmark --ragas            # adds a Ragas section to the benchmark report
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import statistics
from typing import Any

os.environ.setdefault("RAGAS_DO_NOT_TRACK", "true")  # Ragas sends usage analytics by default: turned off

from ragas.embeddings import BaseRagasEmbedding  # noqa: E402
from ragas.llms import InstructorBaseRagasLLM  # noqa: E402
from ragas.metrics.collections import AnswerRelevancy, ContextPrecisionWithoutReference, Faithfulness  # noqa: E402

GROQ_OPENAI_URL = "https://api.groq.com/openai/v1"  # Groq's OpenAI-compatible endpoint, used by Ragas
LLM_METRICS = ["faithfulness", "answer_relevancy", "context_precision"]
ID_METRICS = ["id_context_precision", "id_context_recall"]
RAGAS_METRICS = LLM_METRICS + ID_METRICS
CONCURRENCY = 1  # cases scored at the same time: Ragas prompts are long, Groq's free tier limits tokens per minute
RATE_LIMIT_RETRIES = 8  # on "429 Too Many Requests", wait as long as Groq asks (Retry-After), then try again


# ---------------------------------------------------------------- models for Ragas
def build_ragas_llm(api_key: str, model: str, http_client=None) -> InstructorBaseRagasLLM:
    """A Ragas LLM on Groq. JSON mode works with every Groq model (tool mode doesn't)."""
    import instructor
    from openai import AsyncOpenAI
    from ragas.llms import llm_factory

    # The OpenAI client retries rate limits by itself, waiting the time Groq gives in its Retry-After header.
    client = AsyncOpenAI(api_key=api_key or "missing-key", base_url=GROQ_OPENAI_URL, http_client=http_client,
                         max_retries=RATE_LIMIT_RETRIES)
    extra = {"reasoning_effort": "low"} if model.startswith("openai/gpt-oss") else {}
    # Reasoning models spend tokens on thinking: leave room for the JSON after it.
    return llm_factory(model, provider="openai", client=client, mode=instructor.Mode.JSON, max_tokens=4096, **extra)


class RagasEmbeddings(BaseRagasEmbedding):
    """Lets Ragas use the app's own embedding model (BGE), so no extra model is downloaded."""

    def __init__(self, embedder):
        super().__init__()
        self._embedder = embedder

    def embed_text(self, text: str, **kwargs: Any) -> list[float]:
        return list(self._embedder.encode_documents([text])[0])

    async def aembed_text(self, text: str, **kwargs: Any) -> list[float]:
        return (await asyncio.to_thread(self._embedder.encode_documents, [text]))[0]

    def embed_texts(self, texts: list[str], **kwargs: Any) -> list[list[float]]:
        return [list(v) for v in self._embedder.encode_documents(texts)]

    async def aembed_texts(self, texts: list[str], **kwargs: Any) -> list[list[float]]:
        return await asyncio.to_thread(self.embed_texts, texts)


# ---------------------------------------------------------------- what Ragas reads
def question_text(case: dict) -> str:
    if case["mode"] == "name":
        return f"How do I cook {case['query']}?"
    return f"What can I cook with {', '.join(case['ingredients'])}?"


def answer_text(answer: dict) -> str:
    """The generated answer as plain text: what the user reads."""
    if answer.get("no_match"):
        return answer.get("summary", "")
    parts = [answer.get("recipe_name", ""), answer.get("summary", "")]
    if answer.get("ingredients_used"):
        parts.append("Ingredients: " + "; ".join(answer["ingredients_used"]))
    if answer.get("missing_ingredients"):
        parts.append("You still need: " + ", ".join(answer["missing_ingredients"]))
    parts += [f"Step {i}: {s}" for i, s in enumerate(answer.get("steps", []), start=1)]
    parts += answer.get("tips", [])
    return "\n".join(p for p in parts if p)


def context_text(recipe: dict) -> str:
    """One retrieved recipe as text, as the generator saw it."""
    steps = "\n".join(f"{i}. {s}" for i, s in enumerate(recipe.get("steps", []), start=1))
    return f"{recipe['title']}\nIngredients:\n- " + "\n- ".join(recipe.get("ingredients", [])) + f"\nSteps:\n{steps}"


# ---------------------------------------------------------------- scoring
def id_scores(retrieved_ids: list[str], relevant_ids: list[str]) -> dict:
    """Ragas' ID-based context precision and recall (computed with Ragas' own metric classes)."""
    import warnings

    from ragas.dataset_schema import SingleTurnSample
    with warnings.catch_warnings():  # older Ragas API, still supported in 0.4 (pinned below 0.5)
        warnings.simplefilter("ignore", DeprecationWarning)
        from ragas.metrics import IDBasedContextPrecision, IDBasedContextRecall

    sample = SingleTurnSample(retrieved_context_ids=retrieved_ids, reference_context_ids=relevant_ids)

    async def both():
        return (await IDBasedContextPrecision().single_turn_ascore(sample),
                await IDBasedContextRecall().single_turn_ascore(sample))
    precision, recall = asyncio.run(both()) if retrieved_ids else (0.0, 0.0)
    return {"id_context_precision": round(float(precision), 4), "id_context_recall": round(float(recall), 4)}


class RagasScorer:
    def __init__(self, llm: InstructorBaseRagasLLM, embeddings: BaseRagasEmbedding):
        self.metrics = {
            "faithfulness": Faithfulness(llm=llm),
            "answer_relevancy": AnswerRelevancy(llm=llm, embeddings=embeddings),
            "context_precision": ContextPrecisionWithoutReference(llm=llm),
        }

    async def score(self, case: dict, answer: dict, contexts: list[dict]) -> dict:
        """The three LLM metrics for one answer (None when there is nothing to score)."""
        if answer.get("no_match") or not contexts:
            return {m: None for m in LLM_METRICS}
        question, response = question_text(case), answer_text(answer)
        texts = [context_text(c) for c in contexts]
        calls = {
            "faithfulness": lambda: self.metrics["faithfulness"].ascore(
                user_input=question, response=response, retrieved_contexts=texts),
            "answer_relevancy": lambda: self.metrics["answer_relevancy"].ascore(user_input=question, response=response),
            "context_precision": lambda: self.metrics["context_precision"].ascore(
                user_input=question, response=response, retrieved_contexts=texts),
        }
        out: dict[str, Any] = {}
        for name, call in calls.items():
            try:
                result = await call()
                value = float(result.value)
                out[name] = None if value != value else round(value, 4)  # NaN -> no score
            except Exception as exc:  # a failed metric must not stop the others
                out[name] = None
                out.setdefault("errors", {})[name] = str(exc)[:200]
        return out


def score_rows(rows: list[dict], cases: dict[str, dict], scorer: RagasScorer | None) -> dict:
    """
    rows: generation results with "id", "answer" and "contexts" (see generation_eval.run).
    scorer: None = ID-based metrics only (no LLM call).
    """
    async def llm_scores():
        semaphore = asyncio.Semaphore(CONCURRENCY)

        async def one(row):
            async with semaphore:
                return await scorer.score(cases[row["id"]], row["answer"], row.get("contexts", []))
        return await asyncio.gather(*(one(r) for r in rows))

    llm = asyncio.run(llm_scores()) if scorer else [{} for _ in rows]
    scored = []
    for row, llm_part in zip(rows, llm):
        ids = [c["id"] for c in row.get("contexts", [])]
        scored.append({"id": row["id"], "mode": row.get("mode"), **llm_part,
                       **id_scores(ids, list(cases[row["id"]]["relevant"]))})

    def mean(metric):
        values = [r[metric] for r in scored if r.get(metric) is not None]
        return round(statistics.mean(values), 4) if values else None

    metrics = RAGAS_METRICS if scorer else ID_METRICS
    return {"n_cases": len(scored), "summary": {m: mean(m) for m in metrics},
            "scored": {m: sum(r.get(m) is not None for r in scored) for m in metrics},
            "errors": sum(1 for r in scored if r.get("errors")), "rows": scored}


# ---------------------------------------------------------------- command line
def main() -> None:
    from evaluation.generation_eval import build_generate_fn
    from evaluation.generation_eval import run as run_generation
    from evaluation.retrieval_eval import load_testset
    from evaluation.runtime import EvalRuntime

    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--testset", default="evaluation/testset.jsonl")
    p.add_argument("--cases", type=int, default=10, help="number of test cases (about 10 Groq calls per case)")
    p.add_argument("--no-llm", action="store_true", help="ID-based metrics only: search only, no Groq call at all")
    p.add_argument("--out", default="reports/ragas.json")
    a = p.parse_args()

    runtime = EvalRuntime()
    cases = load_testset(a.testset)[: a.cases]
    s = runtime.c.settings
    if a.no_llm:  # the ID-based metrics only need what the search retrieved
        from evaluation.runtime import case_to_query
        print(f"Searching {len(cases)} queries (no LLM call), then scoring them with Ragas' ID-based metrics")
        rows = [{"id": c["id"], "mode": c["mode"], "answer": {"no_match": True},
                 "contexts": [{"id": h.id} for h in runtime.run(runtime.c.pipeline.retrieve(case_to_query(c)))]}
                for c in cases]
        scorer = None
    else:
        print(f"Generating {len(cases)} answers, then scoring them with Ragas ({s.ragas_model})")
        rows = run_generation(build_generate_fn(runtime), cases, None)["rows"]
        scorer = RagasScorer(build_ragas_llm(s.groq_judge_api_key, s.ragas_model), RagasEmbeddings(runtime.c.embedder))
    report = score_rows(rows, {c["id"]: c for c in cases}, scorer)

    errors = [e for r in report["rows"] for e in r.get("errors", {}).values()]
    if any("RateLimit" in e or "429" in e or "rate limit" in e.lower() for e in errors):
        print("\nSome Ragas calls hit Groq's rate limit even after retrying: wait a few minutes and run again with "
              "fewer --cases, or set RAGAS_MODEL in AI/.env to another Groq model.")
    print(f"\nRagas, mean over {report['n_cases']} cases (0 to 1, higher is better)")
    for metric, value in report["summary"].items():
        print(f"  {metric:<22}{'n/a' if value is None else f'{value:.3f}'}   (scored: {report['scored'][metric]})")
    if report["errors"]:
        print(f"  {report['errors']} case(s) had a metric error: see {a.out}")
    from pathlib import Path
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Details: {a.out}")


if __name__ == "__main__":
    main()
