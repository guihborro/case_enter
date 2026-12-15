"""Measure how reliably each model extracts Albert's statement.

Runs step 1 several times per model, exactly as run.py does (first attempt and,
if a check fails, one correction attempt), and counts:
  - first try:  answers that passed every check on the first attempt;
  - accepted:   answers that passed every check after at most two attempts;
  - exact:      accepted answers equal to the golden file, field by field;
  - unnoticed:  wrong answers that passed every check. This must stay at zero:
                it is the proof that the checks catch the model's mistakes.
Used to choose the model with evidence instead of by taste.

    python scripts/eval_extraction.py --models gpt-4.1 gpt-4.1-mini --runs 5

The project file is copied with only the model changed; prompts stay the same.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # run as a script from any folder

from src.files import read_json  # noqa: E402
from src.ingest.statement import GRAPH, extract_and_check  # noqa: E402
from src.llm import evaluation  # noqa: E402
from src.paths import CLIENTS_DIR, ROOT  # noqa: E402
from src.qa.compare import differences  # noqa: E402

GOLDEN = read_json(ROOT / "tests/fixtures/albert_statement.json")
TEXT = (CLIENTS_DIR / "albert" / "statement.txt").read_text(encoding="utf-8")


def one_run(project: Path, cache_file: Path) -> dict:
    """Extract the statement once and list the fields that differ from the golden file."""
    record, statement, checks = extract_and_check(TEXT, cache_file, refresh=True, project_file=project)
    return {
        "attempts": record["attempts"],
        "accepted": all(c.passed for c in checks),
        "wrong_fields": differences(GOLDEN, statement.model_dump()),
    }


def main() -> None:
    """Run the evaluation and print one line per model."""
    args = evaluation.parse_args("Measure the statement extraction against the golden file.")
    results = evaluation.run_models(GRAPH, args.models, args.runs, one_run)
    print(evaluation.header_line(f"{'exact':>8}{'unnoticed':>11}"))
    for model in args.models:
        runs = evaluation.finished_runs(results, model)
        exact = sum(1 for r in runs if r["accepted"] and not r["wrong_fields"])
        unnoticed = sum(1 for r in runs if r["accepted"] and r["wrong_fields"])
        extra = f"{exact:>4}/{len(runs):<3}{unnoticed:>7}    "
        print(evaluation.summary_line(model, evaluation.model_stats(results, model), extra))
    print(f"details: {evaluation.save_details('extraction', results).relative_to(ROOT)}")


if __name__ == "__main__":
    main()
