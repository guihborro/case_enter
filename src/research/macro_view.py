"""Step 3: research report -> macro_view.json, once per month for every client.

The LLM (Rivet graph 'read_macro_view') reads the XP macro report and returns,
for six fixed themes, the direction the report expects, a one-sentence summary
and a quote copied from the report as evidence. macro_checks.py decides whether
we trust it: one correction attempt with the failed checks, then the run stops.
The code, not the LLM, then turns themes into favorable or unfavorable asset
segments (config/research_mapping.yaml, in the profile rules step).

Which report: the latest one published on or before the letter's date, from
data/research/xp_macro_<YYYY-MM-DD>.txt. A letter may only use what was public.

Calls follow the pattern of every LLM step (src/llm/checked_call.py); the
answer is cached in macro_view_extraction.json.
"""

from datetime import date
from pathlib import Path

from src.llm import rivet
from src.llm.checked_call import StepRejected, call_with_checks, retry_feedback, save_step_result
from src.paths import RESEARCH_DIR
from src.qa.check import Check
from src.research.macro_checks import run_all_checks
from src.research.macro_schema import MacroView

GRAPH = "read_macro_view"
RETRY_ADVICE = (
    "Fix only what they point to. An evidence quote must be copied word for word from the report, "
    "leaving out only side-column text that interrupts it. A number in a summary must be written "
    "in the report."
)


class MacroViewRejected(StepRejected):
    """The reading of the research report failed its checks twice."""

    step = "macro view"


def latest_report(reference: date, folder: Path = RESEARCH_DIR) -> tuple[Path, date]:
    """The latest report published on or before the reference date: a letter may only use what was public.

    Reports are data/research/xp_macro_<YYYY-MM-DD>.txt, named by publication date.
    """
    published = []
    for path in folder.glob("xp_macro_*.txt"):
        day = date.fromisoformat(path.stem.removeprefix("xp_macro_"))
        if day <= reference:
            published.append((day, path))
    if not published:
        raise FileNotFoundError(f"no research report in {folder} published on or before {reference}")
    day, path = max(published)
    return path, day


def response_schema() -> dict:
    """JSON schema sent to the model to force this exact structure."""
    return MacroView.model_json_schema()


def feedback(previous: dict | None, failures: list[Check]) -> str:
    """Text for the graph's 'feedback' input; see checked_call.retry_feedback."""
    return retry_feedback(previous, failures, "answer", RETRY_ADVICE)


def read_and_check(
    report_text: str, report_date: str, cache_file: Path, refresh: bool = False, project_file: Path = rivet.PROJECT_FILE
) -> tuple[dict, MacroView | None, list[Check]]:
    """Read the report with the LLM (or reuse the cache) and check the answer.

    Returns:
        (record saved in the cache, parsed view or None, checks).
    """
    return call_with_checks(
        GRAPH,
        {"report_text": report_text, "response_schema": response_schema()},
        "macro_view",
        lambda answer: run_all_checks(answer, report_text, report_date),
        feedback,
        cache_file,
        refresh,
        project_file,
    )


def build_macro_view(reference: date, out_dir: Path, refresh: bool = False, research_dir: Path = RESEARCH_DIR) -> Path:
    """Read the latest report before the reference date and write out_dir/macro_view.json.

    Args:
        reference: the letter's date.
        out_dir: the month's shared folder (output/_monthly/<YYYY-MM>/).
        refresh: ask the LLM again even if a cached answer exists.
        research_dir: where the reports are (tests use another folder).

    Raises:
        MacroViewRejected: the answer failed its checks twice (macro_view_rejected.json says which).
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    report_file, published = latest_report(reference, research_dir)
    text = report_file.read_text(encoding="utf-8")
    record, view, checks = read_and_check(text, published.isoformat(), out_dir / "macro_view_extraction.json", refresh)
    return save_step_result(
        out_dir / "macro_view.json",
        view.model_dump() if view else {},
        checks,
        {"report": report_file.name, "answer": record["answer"]},
        MacroViewRejected,
    )
