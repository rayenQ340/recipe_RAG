"""The benchmark runs end to end on the real knowledge base (stand-in models) and writes its report."""
import json

from fakes import FakeEmbedder, FakeGeneratorLLM, FakeJudgeLLM, FakeReranker, fake_groq_openai
from qdrant_client import AsyncQdrantClient

from ai.config import Settings
from ai.factory import build_components
from ai.ingestion.ingest import ingest, recipe_files
from evaluation.benchmark import CONFIGS, benchmark_generation, benchmark_retrieval, write_report
from evaluation.generation_eval import AppJudge, build_generate_fn
from evaluation.retrieval_eval import build_retrieve_fn, load_testset
from evaluation.runtime import EvalRuntime

TESTSET = "evaluation/testset.jsonl"


def test_testset_is_labeled_and_varied():
    cases = load_testset(TESTSET)
    assert len(cases) >= 50 and len({c["id"] for c in cases}) == len(cases)
    assert {c["type"] for c in cases} == {"exact", "local_name", "typo", "description", "ingredients", "filtered"}
    assert all(c["relevant"] for c in cases)


def test_benchmark_writes_tables_and_charts(tmp_path):
    settings = Settings(_env_file=None, qdrant_url=str(tmp_path / "qdrant"), embedding_dim=64)
    ingest(settings, recipe_files(settings, None), drop=True, embedder=FakeEmbedder())
    runtime = EvalRuntime(lambda: build_components(
        settings, embedder=FakeEmbedder(), reranker=FakeReranker(), generator_llm=FakeGeneratorLLM(),
        judge_llm=FakeJudgeLLM(), qdrant=AsyncQdrantClient(path=settings.qdrant_url)))
    testset = load_testset(TESTSET)

    retrieval = benchmark_retrieval(build_retrieve_fn(runtime), testset)
    assert set(retrieval["configs"]) == set(CONFIGS)
    assert retrieval["configs"]["hybrid"]["by_type"]["filtered"]["n"] == 6
    generation = benchmark_generation({"with_check": build_generate_fn(runtime, allow_retry=True),
                                       "without_check": build_generate_fn(runtime, allow_retry=False)},
                                      testset[:4], AppJudge(runtime))
    assert generation["with_check"]["summary"]["markers_valid"] == 1.0  # the fake cites [1]

    from evaluation.ragas_eval import RagasEmbeddings, RagasScorer, build_ragas_llm, score_rows
    ragas_scorer = RagasScorer(build_ragas_llm("key", "openai/gpt-oss-20b", http_client=fake_groq_openai()),
                               RagasEmbeddings(FakeEmbedder()))
    by_id = {c["id"]: c for c in testset}
    ragas = {v: score_rows(r["rows"], by_id, ragas_scorer) for v, r in generation.items()}
    assert ragas["with_check"]["summary"]["faithfulness"] == 1.0
    assert ragas["with_check"]["summary"]["id_context_recall"] is not None

    report = write_report(retrieval, generation, tmp_path / "out", {"created_at": "now"}, ragas)
    text = report.read_text()
    assert "| Hybrid + rerank |" in text and "MRR by query type" in text and "LLM-as-a-judge" in text
    assert "## 3. Ragas" in text and "| Faithfulness |" in text
    for chart in ("retrieval_overall", "retrieval_by_type", "generation_checks", "judge_scores", "ragas_scores"):
        assert (tmp_path / "out" / f"{chart}.png").stat().st_size > 10_000
    assert json.loads((tmp_path / "out" / "results.json").read_text())["retrieval"]["n_cases"] == len(testset)
