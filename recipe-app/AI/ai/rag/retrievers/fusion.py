"""
Reciprocal Rank Fusion (RRF): merges several ranked lists into one.

Each retriever's scores live on different scales (cosine similarity vs. BM25 vs. overlap ratio),
so we ignore the raw scores and use only the RANK: score(d) = sum over lists of 1 / (k + rank(d)).
A recipe ranked well by both retrievers ends up on top.
"""
from collections import defaultdict

from ai.rag.retrievers.candidate import Candidate


def reciprocal_rank_fusion(rankings: list[list[Candidate]], k: int = 60) -> list[Candidate]:
    fused: dict[str, float] = defaultdict(float)
    for ranking in rankings:
        for rank, candidate in enumerate(ranking, start=1):
            fused[candidate.recipe_id] += 1.0 / (k + rank)
    ordered = sorted(fused.items(), key=lambda item: item[1], reverse=True)
    return [Candidate(recipe_id, score) for recipe_id, score in ordered]
