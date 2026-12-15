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

import argparse
import json
import sys
import tempfile
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.llm import rivet  # noqa: E402
from src.research.macro_view import GRAPH, read_and_check  # noqa: E402

REPORT_DATE = "2025-02-06"
TEXT = (ROOT / "data" / "research" / f"xp_macro_{REPORT_DATE}.txt").read_text(encoding="utf-8")
GOLDEN = json.loads((ROOT / "tests" / "fixtures" / f"macro_view_{REPORT_DATE}.json").read_text(encoding="utf-8"))
GOLDEN_DIRECTIONS = {t["theme"]: t["direction"] for t in GOLDEN["themes"]}


def one_run(model: str, project: Path, cache_file: Path) -> dict:
    started = time.perf_counter()
    try:
        record, view, checks = read_and_check(TEXT, REPORT_DATE, cache_file, refresh=True, project_file=project)
    except rivet.RivetError as error:
        return {"model": model, "error": str(error)[-300:]}
    directions = {t.theme: t.direction for t in view.themes} if view else {}
    return {
        "model": model,
        "seconds": round(time.perf_counter() - started, 1),
        "attempts": record["attempts"],
        "accepted": all(c.passed for c in checks),
        "different_themes": sorted(t for t, d in GOLDEN_DIRECTIONS.items() if directions.get(t) != d),
        "answer": record["answer"],
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--models", nargs="+", default=["gpt-4.1", "gpt-4.1-mini"])
    parser.add_argument("--runs", type=int, default=5)
    args = parser.parse_args()

    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        jobs = [(m, rivet.project_with_model(GRAPH, m, folder), folder / f"{m}_{i}.json")
                for m in args.models for i in range(args.runs)]
        with ThreadPoolExecutor(max_workers=5) as pool:
            results = list(pool.map(lambda job: one_run(*job), jobs))

    print(f"{'model':<14}{'first try':>10}{'accepted':>10}{'same view':>11}{'tokens/run':>12}{'s/run':>7}  themes read differently")
    for model in args.models:
        runs = [r for r in results if r["model"] == model and "error" not in r]
        n = len(runs) or 1
        first = sum(1 for r in runs if not r["attempts"][0]["failed_checks"])
        accepted = sum(1 for r in runs if r["accepted"])
        same = sum(1 for r in runs if r["accepted"] and not r["different_themes"])
        differing = Counter(t for r in runs if r["accepted"] for t in r["different_themes"])
        tokens = sum(a["tokens"]["total_tokens"] or 0 for r in runs for a in r["attempts"]) / n
        seconds = sum(r["seconds"] for r in runs) / n
        errors = sum(1 for r in results if r["model"] == model and "error" in r)
        print(f"{model:<14}{first:>6}/{len(runs):<3}{accepted:>6}/{len(runs):<3}{same:>7}/{len(runs):<3}"
              f"{tokens:>12.0f}{seconds:>7.1f}  {dict(differing) or '-'}"
              + (f"  ({errors} errors)" if errors else ""))

    out = ROOT / "output" / "eval" / f"macro_view_{datetime.now():%Y%m%d_%H%M%S}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"details: {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
