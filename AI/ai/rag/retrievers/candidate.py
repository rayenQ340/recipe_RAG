from dataclasses import dataclass


@dataclass(frozen=True)
class Candidate:
    """A recipe id proposed by a retriever, with that retriever's score (higher = better)."""
    recipe_id: str
    score: float
