"""Checks on the judge's answer (step 8).

The scores are an opinion, and code does not second-guess them. What code
checks is that the opinion rests on the letter: each criterion quotes a
passage that is really in the letter, long enough to point to a sentence, and
gives a short reason in Portuguese the advisor can read. An invented passage,
an empty reason or a reason in English fails, and the judge gets one correction.
"""

from pydantic import ValidationError

from src.judge.judge_schema import CRITERIA, Review
from src.qa.check import Check
from src.qa.text import english_words, normalize

MIN_EVIDENCE_WORDS = 5  # enough to find the sentence in the letter
MAX_REASON_WORDS = 60  # one or two sentences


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
    """Each criterion: its passage is in the letter and long enough; its reason is short and in Portuguese."""
    letter = normalize(letter_text)
    scores = {name: getattr(review, name) for name in CRITERIA}
    not_in_letter = [n for n, s in scores.items() if not _in_letter(s.evidence, letter)]
    too_short = [n for n, s in scores.items() if len(s.evidence.split()) < MIN_EVIDENCE_WORDS]
    no_reason = [n for n, s in scores.items() if not s.reason.strip()]
    too_long = [n for n, s in scores.items() if len(s.reason.split()) > MAX_REASON_WORDS]
    english = [n for n, s in scores.items() if english_words(s.reason)]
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
        Check("every criterion has a reason", not no_reason, f"no reason: {no_reason or 'none'}"),
        Check(
            f"every reason has at most {MAX_REASON_WORDS} words",
            not too_long,
            f"too long: {too_long or 'none'}",
        ),
        Check("every reason is in Portuguese", not english, f"in English: {english or 'none'}"),
    ]


def check_answer(answer: dict, letter_text: str) -> tuple[Review | None, list[Check]]:
    """All the judge's checks: the schema first, then the rest if it parsed."""
    review, schema = schema_check(answer)
    if review is None:
        return None, [schema]
    return review, [schema, *review_checks(review, letter_text)]
