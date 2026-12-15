"""Step 1: account statement -> portfolio.json.

The LLM (Rivet graph 'extract_statement') reads the statement text and returns
every field in a fixed schema. The checks in statement_checks.py decide whether
we trust it, with the pattern every LLM step follows (src/llm/checked_call.py):
one correction attempt with the failed checks, then the run stops and the
failures are saved. The answer is cached in statement_extraction.json.
"""

import json
from pathlib import Path

from src.ingest.statement_checks import run_all_checks
from src.ingest.statement_schema import Statement, response_schema
from src.llm import rivet
from src.llm.checked_call import call_with_checks, sha256, write_json
from src.qa.check import Check, failed

GRAPH = "extract_statement"


class StatementRejected(Exception):
    def __init__(self, failures: list[Check], report: Path):
        self.failures = failures
        self.report = report
        super().__init__(f"{len(failures)} statement check(s) failed; see {report}")


def feedback(previous: dict | None, failures: list[Check]) -> str:
    """What the model reads on a new attempt: its last answer and the checks it failed.

    Without its last answer the model extracts everything again and may slip on
    another field; with it, it only has to re-read the values the checks point to.
    The corrected answer goes through every check again, so it cannot pass by
    just making the sums match: each value must still be written in the statement.
    """
    if not failures:
        return ""
    lines = "\n".join(f"- {c.name}: {c.detail}" for c in failures)
    return (
        "\nYour previous extraction of this statement failed the checks below. "
        "Find each value involved in the statement and copy it again, exactly as written. "
        "A failed sum means one of its values was misread: never change a correct value "
        "to make a sum match. Return the full extraction; keep the other values as they were.\n"
        f"Failed checks:\n{lines}\n"
        f"<previous_extraction>\n{json.dumps(previous, ensure_ascii=False)}\n</previous_extraction>\n"
    )


def extract_and_check(text: str, cache_file: Path, refresh: bool = False,
                      project_file: Path = rivet.PROJECT_FILE) -> tuple[dict, Statement, list[Check]]:
    """Extract the statement with the LLM (or reuse the cache) and check it.

    Returns (record saved in the cache, parsed statement, checks).
    """
    def check(answer: dict) -> tuple[Statement, list[Check]]:
        statement = Statement.model_validate(answer)
        return statement, run_all_checks(statement, text)

    return call_with_checks(GRAPH, {"statement_text": text, "response_schema": response_schema()},
                            "statement", check, feedback, cache_file, refresh, project_file)


def build_portfolio(client_dir: Path, out_dir: Path, refresh: bool = False) -> Path:
    source = client_dir / "statement.txt"
    text = source.read_text(encoding="utf-8")

    record, statement, checks = extract_and_check(text, out_dir / "statement_extraction.json", refresh)
    failures = failed(checks)

    result = {
        "source": {"file": source.relative_to(rivet.ROOT).as_posix(), "sha256": sha256(text)},
        "extraction": {"graph": GRAPH, "created_at": record["created_at"], "attempts": record["attempts"]},
        "checks": {
            "passed": len(checks) - len(failures),
            "failed": len(failures),
            "details": [c.as_dict() for c in checks],
        },
        "statement": statement.model_dump(),
    }

    accepted, rejected = out_dir / "portfolio.json", out_dir / "portfolio_rejected.json"
    if failures:
        accepted.unlink(missing_ok=True)
        write_json(rejected, result)
        raise StatementRejected(failures, rejected)

    rejected.unlink(missing_ok=True)
    write_json(accepted, result)
    return accepted
