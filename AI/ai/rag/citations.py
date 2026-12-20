"""
Citations: the generator cites the context recipes by number ("Fry the onions [1]."), and every number
becomes a source the user can open: recipe, book, chapter and pages.

Context recipes are numbered from 1 in the order given to the generator (see prompts.format_context).
"""
import re

from ai.schemas import Citation, GeneratedAnswer, RecipeHit

MARKER = re.compile(r"\[(\d{1,2})\]")


def answer_texts(answer: GeneratedAnswer) -> list[str]:
    """Every piece of the answer that may carry [n] markers."""
    return [answer.summary, *answer.ingredients_used, *answer.steps, *answer.tips, *answer.substitutions]


def cited_numbers(answer: GeneratedAnswer) -> set[int]:
    return {int(n) for text in answer_texts(answer) for n in MARKER.findall(text)}


def citation_problems(answer: GeneratedAnswer, hits: list[RecipeHit]) -> list[str]:
    """What is wrong with the answer's citations, each as a note the generator can act on."""
    if answer.no_match:
        return []
    known_ids = {hit.id for hit in hits}
    numbers = cited_numbers(answer)
    problems = []
    unknown_ids = [i for i in answer.source_recipe_ids if i not in known_ids]
    out_of_range = sorted(n for n in numbers if not 1 <= n <= len(hits))
    if unknown_ids or out_of_range:
        bad = ", ".join([*unknown_ids, *(f"[{n}]" for n in out_of_range)])
        problems.append(f"NOTE: you cited sources that are not in CONTEXT ({bad}). Use only the numbers "
                        f"[1] to [{len(hits)}] and the ids shown in CONTEXT.")
    if not numbers and answer.steps:
        problems.append("NOTE: add the source number in brackets, e.g. [1], after every step you wrote.")
    return problems


def build_citations(answer: GeneratedAnswer, hits: list[RecipeHit]) -> list[Citation]:
    """The sources of the answer: every valid cited number, plus recipes listed in source_recipe_ids."""
    if answer.no_match:
        return []
    numbers = {n for n in cited_numbers(answer) if 1 <= n <= len(hits)}
    numbers |= {i for i, hit in enumerate(hits, start=1) if hit.id in answer.source_recipe_ids}
    return [Citation(number=n, recipe_id=hits[n - 1].id, title=hits[n - 1].title, book=hits[n - 1].book,
                     chapter=hits[n - 1].chapter, pages=hits[n - 1].pages, text=hits[n - 1].citation)
            for n in sorted(numbers)]


def strip_invalid_markers(answer: GeneratedAnswer, hits: list[RecipeHit]) -> GeneratedAnswer:
    """Removes [n] markers that point to no context recipe (last resort, after the retry)."""
    def clean(text: str) -> str:
        return MARKER.sub(lambda m: m.group(0) if 1 <= int(m.group(1)) <= len(hits) else "", text)

    known_ids = {hit.id for hit in hits}
    return answer.model_copy(update={
        "summary": clean(answer.summary), "ingredients_used": [clean(t) for t in answer.ingredients_used],
        "steps": [clean(t) for t in answer.steps], "tips": [clean(t) for t in answer.tips],
        "substitutions": [clean(t) for t in answer.substitutions],
        "source_recipe_ids": [i for i in answer.source_recipe_ids if i in known_ids],
    })
