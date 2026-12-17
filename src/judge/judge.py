"""Step 8: a second LLM reads the finished letter and scores it (judge.json). It never changes the letter.

Code already checked every number, name and rule of the letter (step 6). What
code cannot check is how the letter reads for this client: is it clear for
someone without finance training, close and professional, suggesting without
pushing, does it say why for each move. The judge (Rivet graph
'judge_letter', gpt-4.1, temperature 0) scores each from 1 to 5 on a scale
whose levels are written in its rules, and quotes the weakest passage; code
checks the passages (judge_checks.py), with the pattern every LLM step
follows (src/llm/checked_call.py).

The judge reads only the paragraphs the LLM wrote and their headings: no
greeting, so no name; no fixed text written by code (notes, legal notice).

A score is a pointer, never a gate: the code checks decide whether a letter
can go to the advisor. The scores order the advisor's reading (letters with a
low score first) and compare prompts or models (scripts/eval_judge.py). If the
judge fails its checks twice, the letter goes on without a score, and the
advisor sheet asks for a careful reading.
"""

from pathlib import Path
from statistics import mean

from src.files import read_json
from src.judge.judge_checks import check_answer
from src.judge.judge_schema import CRITERIA, Review
from src.llm import rivet
from src.llm.checked_call import StepRejected, call_with_checks, llm_summary, retry_feedback
from src.qa.check import Check, save_step_result

GRAPH = "judge_letter"
RETRY_ADVICE = (
    "Fix only those criteria: copy the passage exactly as the letter writes it, "
    "and write a short reason in Portuguese. Keep the scores unless the new passage changes them."
)
JUDGED_BLOCKS = ("heading", "paragraph")  # what the LLM wrote, under its headings
TO_READ_BELOW = 4  # a criterion scored 3 or less is a passage the advisor should read


class JudgeRejected(StepRejected):
    """The judge's answer failed its checks twice: the letter has no score."""

    step = "judge"


def letter_for_judge(blocks: list[dict]) -> str:
    """The text the judge reads: the headings and paragraphs of letter.json, one per line."""
    return "\n\n".join(b["text"] for b in blocks if b["type"] in JUDGED_BLOCKS)


def feedback(previous: dict | None, failures: list[Check]) -> str:
    """Text for the graph's 'feedback' input; see checked_call.retry_feedback."""
    return retry_feedback(previous, failures, "review", RETRY_ADVICE)


def judge_text(
    letter_text: str, cache_file: Path, refresh: bool = False, project_file: Path = rivet.PROJECT_FILE
) -> tuple[dict, Review | None, list[Check]]:
    """Ask the judge to score a letter's text (or reuse the cache) and check its answer.

    Any letter's text works, ours or the v1 letter: scripts/eval_judge.py uses it on both.

    Returns:
        (record saved in the cache, parsed review or None, checks).
    """
    inputs = {"letter": letter_text, "response_schema": Review.model_json_schema()}
    return call_with_checks(
        GRAPH,
        inputs,
        "review",
        lambda answer: check_answer(answer, letter_text),
        feedback,
        cache_file,
        refresh,
        project_file,
    )


def summary(review: Review) -> dict:
    """Each criterion's score with its label, the lowest and the average score, and what to read."""
    scores = {name: {"label": label, **getattr(review, name).model_dump()} for name, label in CRITERIA.items()}
    values = [s["score"] for s in scores.values()]
    return {
        "scores": scores,
        "lowest": min(values),
        "average": round(mean(values), 2),
        "to_read": [name for name, s in scores.items() if s["score"] < TO_READ_BELOW],
    }


def build_judgement(out_dir: Path, refresh: bool = False, project_file: Path = rivet.PROJECT_FILE) -> Path:
    """Write out_dir/judge.json: the judge's scores of letter.json.

    Args:
        out_dir: the client's output folder for the month, with letter.json.
        refresh: ask the LLM again even if a cached answer exists.
        project_file: another Rivet project, only in evaluations.

    Raises:
        JudgeRejected: the judge's answer failed its checks twice (judge_rejected.json says which).
    """
    letter = read_json(out_dir / "letter.json")
    record, review, checks = judge_text(
        letter_for_judge(letter["blocks"]), out_dir / "judge_llm.json", refresh, project_file
    )
    result = {}
    if all(c.passed for c in checks):
        result = {
            "reference_date": letter["reference_date"],
            "llm": llm_summary(record),
            "checks": {"passed": len(checks), "failed": 0, "details": [c.as_dict() for c in checks]},
            **summary(review),
        }
    return save_step_result(out_dir / "judge.json", result, checks, {"answer": record["answer"]}, JudgeRejected)
