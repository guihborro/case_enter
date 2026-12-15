"""Measure how reliably each model reads the macro view of the research report.

Runs step 3 several times per model, exactly as run.py does (first attempt and,
if a check fails, one correction attempt), and counts:
  - first try: answers that passed every check on the first attempt;
  - accepted:  answers that passed every check after at most two attempts;
  - same view: accepted answers with the same direction as the golden file on
               all six themes. The checks prove the quotes and numbers are in the
               report; only this comparison says whether the reading is right.
Used to choose the model with evidence instead of by taste.

    python scripts/eval_macro_view.py --models gpt-4.1 gpt-4.1-mini --runs 5

The project file is copied with only the model changed; prompts stay the same.
"""

import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # run as a script from any folder

from src.files import read_json  # noqa: E402
from src.llm import evaluation  # noqa: E402
from src.paths import RESEARCH_DIR, ROOT  # noqa: E402
from src.research.macro_view import GRAPH, read_and_check  # noqa: E402

REPORT_DATE = "2025-02-06"
TEXT = (RESEARCH_DIR / f"xp_macro_{REPORT_DATE}.txt").read_text(encoding="utf-8")
GOLDEN = read_json(ROOT / "tests" / "fixtures" / f"macro_view_{REPORT_DATE}.json")
GOLDEN_DIRECTIONS = {t["theme"]: t["direction"] for t in GOLDEN["themes"]}


def one_run(project: Path, cache_file: Path) -> dict:
    """Read the report once and list the themes whose direction differs from the golden file."""
    record, view, checks = read_and_check(TEXT, REPORT_DATE, cache_file, refresh=True, project_file=project)
    directions = {t.theme: t.direction for t in view.themes} if view else {}
    return {
        "attempts": record["attempts"],
        "accepted": all(c.passed for c in checks),
        "different_themes": sorted(t for t, d in GOLDEN_DIRECTIONS.items() if directions.get(t) != d),
        "answer": record["answer"],
    }


def main() -> None:
    """Run the evaluation and print one line per model."""
    args = evaluation.parse_args("Measure the reading of the research report against the golden file.")
    results = evaluation.run_models(GRAPH, args.models, args.runs, one_run)
    print(evaluation.header_line(f"{'same view':>11}") + "  themes read differently")
    for model in args.models:
        runs = evaluation.finished_runs(results, model)
        same = sum(1 for r in runs if r["accepted"] and not r["different_themes"])
        differing = Counter(t for r in runs if r["accepted"] for t in r["different_themes"])
        line = evaluation.summary_line(model, evaluation.model_stats(results, model), f"{same:>7}/{len(runs):<3}")
        print(f"{line}  {dict(differing) or '-'}")
    print(f"details: {evaluation.save_details('macro_view', results).relative_to(ROOT)}")


if __name__ == "__main__":
    main()
