"""Step 3: research report -> macro_view.json, once per month for every client.

The LLM (Rivet graph 'read_macro_view') reads the XP macro report and returns,
for six fixed themes, the direction the report expects, a one-sentence summary
and a quote copied from the report as evidence. macro_checks.py decides whether
we trust it. If a check fails, the model gets one more attempt with the list of
failed checks; if it fails again, the run stops and the failures are saved.
The code, not the LLM, then turns themes into favorable or unfavorable asset
segments (config/research_mapping.yaml, in the profile rules step).

Which report: the latest one published on or before the letter's date, from
data/research/xp_macro_<YYYY-MM-DD>.txt. A letter may only use what was public.

The answer is cached in macro_view_extraction.json and reused while the report,
this step's Rivet graph and the schema stay the same; --refresh forces a new call.
"""

import hashlib
import json
from datetime import date, datetime
from pathlib import Path

from src.ingest.statement_checks import Check
from src.llm import rivet
from src.research.macro_checks import run_all_checks
from src.research.macro_schema import MacroView

ROOT = Path(__file__).resolve().parents[2]
RESEARCH_DIR = ROOT / "data" / "research"
GRAPH = "read_macro_view"
MAX_ATTEMPTS = 2


class MacroViewRejected(Exception):
    def __init__(self, failures: list[Check], report: Path):
        self.failures = failures
        self.report = report
        super().__init__(f"{len(failures)} macro view check(s) failed; see {report}")


def latest_report(reference: date, folder: Path = RESEARCH_DIR) -> tuple[Path, date]:
    """The latest report published on or before the reference date."""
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


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _cache_key(report_text: str, project_file: Path) -> dict:
    return {
        "report_sha256": _sha256(report_text.encode("utf-8")),
        "rivet_graph_sha256": rivet.graph_sha256(GRAPH, project_file),
        "schema_sha256": _sha256(json.dumps(response_schema(), sort_keys=True).encode("utf-8")),
    }


def _write_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _tokens(usage: dict | None) -> dict:
    usage = usage or {}  # token counts only: Rivet's cost fields are not reliable
    return {k: usage.get(k) for k in ("prompt_tokens", "completion_tokens", "total_tokens")}


def feedback(previous: dict | None, failures: list[Check]) -> str:
    """What the model reads on a new attempt: its last answer and the checks it failed."""
    if not failures:
        return ""
    lines = "\n".join(f"- {c.name}: {c.detail}" for c in failures)
    return (
        "\nYour previous answer for this report failed the checks below. Fix only what they point to. "
        "An evidence quote must be copied word for word from the report, leaving out only side-column "
        "text that interrupts it. A number in a summary must be written in the report. "
        "Return the full answer.\n"
        f"Failed checks:\n{lines}\n"
        f"<previous_answer>\n{json.dumps(previous, ensure_ascii=False)}\n</previous_answer>\n"
    )


def read_and_check(report_text: str, report_date: str, cache_file: Path, refresh: bool = False,
                   project_file: Path = rivet.PROJECT_FILE) -> tuple[dict, MacroView | None, list[Check]]:
    """Read the report with the LLM (or reuse the cache) and check the answer.

    Returns (record saved in the cache, parsed view or None, checks).
    """
    key = _cache_key(report_text, project_file)
    if cache_file.exists() and not refresh:
        cached = json.loads(cache_file.read_text(encoding="utf-8"))
        if cached.get("cache_key") == key:
            view, checks = run_all_checks(cached["answer"], report_text, report_date)
            return cached, view, checks

    attempts, answer, view, failures = [], None, None, []
    for number in range(1, MAX_ATTEMPTS + 1):
        outputs = rivet.run_graph(GRAPH, {
            "report_text": report_text,
            "response_schema": response_schema(),
            "feedback": feedback(answer, failures),
        }, project_file=project_file)
        answer = outputs["macro_view"]
        view, checks = run_all_checks(answer, report_text, report_date)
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
        "answer": answer,
    }
    _write_json(cache_file, record)
    return record, view, checks


def build_macro_view(reference: date, out_dir: Path, refresh: bool = False,
                     research_dir: Path = RESEARCH_DIR) -> Path:
    """Write out_dir/macro_view.json, or raise MacroViewRejected with the failed checks."""
    out_dir.mkdir(parents=True, exist_ok=True)
    report_file, published = latest_report(reference, research_dir)
    text = report_file.read_text(encoding="utf-8")
    record, view, checks = read_and_check(text, published.isoformat(),
                                          out_dir / "macro_view_extraction.json", refresh)

    out, rejected = out_dir / "macro_view.json", out_dir / "macro_view_rejected.json"
    failures = [c for c in checks if not c.passed]
    if failures:
        out.unlink(missing_ok=True)  # never leave an older view that looks current
        _write_json(rejected, {"report": report_file.name, "failed_checks": [c.as_dict() for c in failures],
                               "answer": record["answer"]})
        raise MacroViewRejected(failures, rejected)

    rejected.unlink(missing_ok=True)
    _write_json(out, view.model_dump())
    return out
