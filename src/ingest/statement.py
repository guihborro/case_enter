"""Step 1: account statement -> portfolio.json.

The LLM (Rivet graph 'extract_statement') reads the statement text and returns
every field in a fixed schema. The checks in statement_checks.py decide whether
we trust it, with the pattern every LLM step follows (src/llm/checked_call.py):
one correction attempt with the failed checks, then the run stops and the
failures are saved. The answer is cached in statement_extraction.json.
"""

from pathlib import Path

from src.files import sha256
from src.ingest.statement_checks import run_all_checks
from src.ingest.statement_schema import Statement, response_schema
from src.llm import rivet
from src.llm.checked_call import StepRejected, call_with_checks, llm_summary, retry_feedback
from src.paths import ROOT
from src.qa.check import Check, failed, save_step_result

GRAPH = "extract_statement"

# A failed sum means one of its values was misread. Without this advice the
# model tends to "fix" a correct value until the sum matches.
RETRY_ADVICE = (
    "Find each value involved in the statement and copy it again, exactly as written. "
    "A failed sum means one of its values was misread: never change a correct value "
    "to make a sum match. Keep the other values as they were."
)


class StatementRejected(StepRejected):
    """The statement extraction failed its checks twice."""

    step = "statement"


def feedback(previous: dict | None, failures: list[Check]) -> str:
    """Text for the graph's 'feedback' input; see checked_call.retry_feedback."""
    return retry_feedback(previous, failures, "extraction", RETRY_ADVICE)


def extract_and_check(
    text: str, cache_file: Path, refresh: bool = False, project_file: Path = rivet.PROJECT_FILE
) -> tuple[dict, Statement, list[Check]]:
    """Extract the statement with the LLM (or reuse the cache) and check it.

    Returns:
        (record saved in the cache, parsed statement, checks).
    """

    def check(answer: dict) -> tuple[Statement, list[Check]]:
        """Parse the answer and run every statement check on it."""
        statement = Statement.model_validate(answer)
        return statement, run_all_checks(statement, text)

    return call_with_checks(
        GRAPH,
        {"statement_text": text, "response_schema": response_schema()},
        "statement",
        check,
        feedback,
        cache_file,
        refresh,
        project_file,
    )


def build_portfolio(client_dir: Path, out_dir: Path, refresh: bool = False) -> Path:
    """Read the client's statement.txt and write out_dir/portfolio.json.

    Args:
        client_dir: the client's folder in data/clients/.
        out_dir: the client's output folder for the month.
        refresh: ask the LLM again even if a cached answer exists.

    Returns:
        The path of portfolio.json.

    Raises:
        StatementRejected: the extraction failed its checks twice
            (portfolio_rejected.json says which).
    """
    source = client_dir / "statement.txt"
    text = source.read_text(encoding="utf-8")
    record, statement, checks = extract_and_check(text, out_dir / "statement_extraction.json", refresh)
    failures = failed(checks)
    result = {
        "source": {"file": source.relative_to(ROOT).as_posix(), "sha256": sha256(text)},
        "extraction": llm_summary(record),
        "checks": {
            "passed": len(checks) - len(failures),
            "failed": len(failures),
            "details": [c.as_dict() for c in checks],
        },
        "statement": statement.model_dump(),
    }
    return save_step_result(out_dir / "portfolio.json", result, checks, result, StatementRejected)
