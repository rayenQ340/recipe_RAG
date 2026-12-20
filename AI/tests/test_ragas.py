"""Ragas evaluation: real Ragas metrics, with Groq replaced by a fake OpenAI-compatible server."""
import asyncio

from fakes import FakeEmbedder, fake_groq_openai

from evaluation.ragas_eval import (GROQ_OPENAI_URL, RagasEmbeddings, RagasScorer, answer_text, build_ragas_llm,
                                   id_scores, question_text, score_rows)

CASE = {"id": "q01", "mode": "name", "query": "makroudh", "relevant": {"tn_021": 3}}
ANSWER = {"no_match": False, "recipe_name": "Makroudh", "summary": "Date-filled semolina diamonds [1].",
          "ingredients_used": ["500 g dates [1]"], "missing_ingredients": [], "steps": ["Fill with dates [1]."],
          "tips": [], "source_recipe_ids": ["tn_021"]}
CONTEXTS = [{"id": "tn_021", "title": "Date-Filled Semolina Diamonds (Makroudh)", "ingredients": ["500 g dates"],
             "steps": ["Fill with dates."]},
            {"id": "tn_022", "title": "Chickpea Flour Shortbread", "ingredients": ["flour"], "steps": ["Bake."]}]


def scorer(calls=None) -> RagasScorer:
    llm = build_ragas_llm("key", "openai/gpt-oss-20b", http_client=fake_groq_openai(calls))
    return RagasScorer(llm, RagasEmbeddings(FakeEmbedder()))


def test_ragas_reads_the_question_answer_and_recipes_as_text():
    assert question_text(CASE) == "How do I cook makroudh?"
    assert question_text({"mode": "ingredients", "ingredients": ["eggs", "harissa"]}) == \
        "What can I cook with eggs, harissa?"
    text = answer_text(ANSWER)
    assert "Makroudh" in text and "Ingredients: 500 g dates [1]" in text and "Step 1: Fill with dates [1]." in text


def test_id_based_metrics_use_the_labeled_recipes():
    assert id_scores(["a", "b", "c", "d"], ["a", "x"]) == {"id_context_precision": 0.25, "id_context_recall": 0.5}
    assert id_scores([], ["a"]) == {"id_context_precision": 0.0, "id_context_recall": 0.0}


def test_llm_metrics_run_through_ragas_on_groq():
    calls = []
    scores = asyncio.run(scorer(calls).score(CASE, ANSWER, CONTEXTS))
    assert scores == {"faithfulness": 1.0, "answer_relevancy": 1.0, "context_precision": 1.0}
    assert calls and all(c["model"] == "openai/gpt-oss-20b" and c["response_format"] == {"type": "json_object"}
                         for c in calls)
    assert all(c["reasoning_effort"] == "low" for c in calls)
    assert GROQ_OPENAI_URL.startswith("https://api.groq.com")


def test_no_match_answers_are_not_scored_and_errors_do_not_stop_the_run():
    report = score_rows([{"id": "q01", "mode": "name", "answer": {"no_match": True, "summary": "none"},
                          "contexts": CONTEXTS}], {"q01": CASE}, scorer())
    row = report["rows"][0]
    assert row["faithfulness"] is None and row["id_context_recall"] == 1.0
    assert report["scored"]["faithfulness"] == 0 and report["summary"]["faithfulness"] is None

    broken = RagasScorer(build_ragas_llm("key", "openai/gpt-oss-20b", http_client=fake_groq_openai()),
                         RagasEmbeddings(FakeEmbedder()))
    broken.metrics["faithfulness"].ascore = lambda **kw: (_ for _ in ()).throw(RuntimeError("rate limit"))
    out = asyncio.run(broken.score(CASE, ANSWER, CONTEXTS))
    assert out["faithfulness"] is None and "rate limit" in out["errors"]["faithfulness"]
    assert out["answer_relevancy"] == 1.0


def test_rate_limits_are_waited_out_and_retried():
    calls = []
    llm = build_ragas_llm("key", "openai/gpt-oss-20b", http_client=fake_groq_openai(calls, rate_limited_first=3))
    scores = asyncio.run(RagasScorer(llm, RagasEmbeddings(FakeEmbedder())).score(CASE, ANSWER, CONTEXTS))
    assert scores == {"faithfulness": 1.0, "answer_relevancy": 1.0, "context_precision": 1.0}
