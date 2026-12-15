"""Step 1: account statement -> portfolio.json.

The LLM (Rivet graph 'extract_statement') reads the statement text and returns
every field in a fixed schema. The checks in statement_checks.py decide whether
we trust it. If a check fails, the model gets one more attempt with the list of
failed checks; if it fails again, the run stops and the failures are saved.

The LLM answer is cached in statement_extraction.json and reused while the
statement, its Rivet graph and the schema stay the same. Reruns are free and
give the same result; --refresh forces a new call. Only this step's graph
counts: editing another graph of the Rivet project keeps this cache.
"""

import hashlib
import json
from datetime import datetime
from pathlib import Path

from src.ingest.statement_checks import Check, run_all_checks
from src.ingest.statement_schema import Statement, response_schema
from src.llm import rivet

GRAPH = "extract_statement"
MAX_ATTEMPTS = 2


class StatementRejected(Exception):
    def __init__(self, failures: list[Check], report: Path):
        self.failures = failures
        self.report = report
        super().__init__(f"{len(failures)} statement check(s) failed; see {report}")


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _cache_key(statement_text: str, project_file: Path) -> dict:
    return {
        "statement_sha256": _sha256(statement_text.encode("utf-8")),
        "rivet_graph_sha256": rivet.graph_sha256(GRAPH, project_file),
        "schema_sha256": _sha256(json.dumps(response_schema(), sort_keys=True).encode("utf-8")),
    }


def _write_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _tokens(usage: dict | None) -> dict:
    # Only token counts are kept. Rivet's cost fields are not reliable: with gpt-4.1
    # they came out 1000x too small, and an overridden model is priced as the base one.
    usage = usage or {}
    return {k: usage.get(k) for k in ("prompt_tokens", "completion_tokens", "total_tokens")}


def feedback(previous: Statement | None, failures: list[Check]) -> str:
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
        f"<previous_extraction>\n{previous.model_dump_json()}\n</previous_extraction>\n"
    )


def extract_and_check(text: str, cache_file: Path, refresh: bool = False,
                      project_file: Path = rivet.PROJECT_FILE):
    """Extract the statement with the LLM (or reuse the cache) and check it.

    Returns (record saved in the cache, parsed statement, checks).
    project_file is changed only by evaluations (scripts/eval_extraction.py).
    """
    key = _cache_key(text, project_file)
    if cache_file.exists() and not refresh:
        cached = json.loads(cache_file.read_text(encoding="utf-8"))
        if cached.get("cache_key") == key:
            statement = Statement.model_validate(cached["statement"])
            return cached, statement, run_all_checks(statement, text)

    attempts, statement, failures = [], None, []
    for number in range(1, MAX_ATTEMPTS + 1):
        outputs = rivet.run_graph(GRAPH, {
            "statement_text": text,
            "response_schema": response_schema(),
            "feedback": feedback(statement, failures),
        }, project_file=project_file)
        statement = Statement.model_validate(outputs["statement"])
        checks = run_all_checks(statement, text)
        failures = [c for c in checks if not c.passed]
        attempts.append({
            "attempt": number,
            "tokens": _tokens(outputs.get("usage")),
            "failed_checks": [c.as_dict() for c in failures],
        })
        if not failures:
            break

    record = {
        "cache_key": key,
        "graph": GRAPH,
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "attempts": attempts,
        "statement": statement.model_dump(),
    }
    _write_json(cache_file, record)
    return record, statement, checks


def build_portfolio(client_dir: Path, out_dir: Path, refresh: bool = False) -> Path:
    source = client_dir / "statement.txt"
    text = source.read_text(encoding="utf-8")

    record, statement, checks = extract_and_check(text, out_dir / "statement_extraction.json", refresh)
    failures = [c for c in checks if not c.passed]

    result = {
        "source": {"file": source.relative_to(rivet.ROOT).as_posix(),
                   "sha256": record["cache_key"]["statement_sha256"]},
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
        _write_json(rejected, result)
        raise StatementRejected(failures, rejected)

    rejected.unlink(missing_ok=True)
    _write_json(accepted, result)
    return accepted
