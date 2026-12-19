"""Checks on the judge's answer (step 8).

The verdicts are an opinion, and code does not second-guess them. What code
checks is that the opinion rests on the letter: each criterion quotes a
passage that is really in the letter, long enough to point to a sentence, and
gives a short critique in Portuguese the advisor can read. An invented passage,
an empty critique or a critique in English fails, and the judge gets one correction.
"""

from pydantic import ValidationError

from src.judge.judge_schema import CRITERIA, Review
from src.qa.check import Check
from src.qa.text import english_words, normalize

MIN_EVIDENCE_WORDS = 5  # enough to find the sentence in the letter
MAX_CRITIQUE_WORDS = 60  # one or two sentences


def schema_check(answer: dict) -> tuple[Review | None, Check]:
    """Parse the answer; a schema error becomes a failed check the model can read."""
    try:
        return Review.model_validate(answer), Check("answer fits the schema", True, "")
    except ValidationError as error:
        problems = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in error.errors())
        return None, Check("answer fits the schema", False, problems)


def _in_letter(passage: str, letter: str) -> bool:
    """Is the passage in the letter, word for word (spacing, case and quote marks forgiven)?"""
    return normalize(passage).strip(" \"'.,;:") in letter


def review_checks(review: Review, letter_text: str) -> list[Check]:
    """Each criterion: its passage is in the letter and long enough; its critique is short and in Portuguese."""
    letter = normalize(letter_text)
    verdicts = {name: getattr(review, name) for name in CRITERIA}
    not_in_letter = [n for n, v in verdicts.items() if not _in_letter(v.evidence, letter)]
    too_short = [n for n, v in verdicts.items() if len(v.evidence.split()) < MIN_EVIDENCE_WORDS]
    no_critique = [n for n, v in verdicts.items() if not v.critique.strip()]
    too_long = [n for n, v in verdicts.items() if len(v.critique.split()) > MAX_CRITIQUE_WORDS]
    english = [n for n, v in verdicts.items() if english_words(v.critique)]
    return [
        Check(
            "every passage is in the letter, word for word",
            not not_in_letter,
            f"not in the letter: {not_in_letter or 'none'}",
        ),
        Check(
            f"every passage has at least {MIN_EVIDENCE_WORDS} words",
            not too_short,
            f"too short: {too_short or 'none'}",
        ),
        Check("every criterion has a critique", not no_critique, f"no critique: {no_critique or 'none'}"),
        Check(
            f"every critique has at most {MAX_CRITIQUE_WORDS} words",
            not too_long,
            f"too long: {too_long or 'none'}",
        ),
        Check("every critique is in Portuguese", not english, f"in English: {english or 'none'}"),
    ]


def check_answer(answer: dict, letter_text: str) -> tuple[Review | None, list[Check]]:
    """All the judge's checks: the schema first, then the rest if it parsed."""
    review, schema = schema_check(answer)
    if review is None:
        return None, [schema]
    return review, [schema, *review_checks(review, letter_text)]
