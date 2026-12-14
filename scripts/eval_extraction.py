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

import argparse
import json
import re
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.ingest.statement import extract_and_check  # noqa: E402
from src.llm import rivet  # noqa: E402
from src.qa.compare import differences  # noqa: E402

GOLDEN = json.loads((ROOT / "tests/fixtures/albert_statement.json").read_text(encoding="utf-8"))
TEXT = (ROOT / "data/clients/albert/statement.txt").read_text(encoding="utf-8")


def project_with_model(model: str, folder: Path) -> Path:
    text = rivet.PROJECT_FILE.read_text(encoding="utf-8")
    text, replaced = re.subn(r"overrideModel: .*", f"overrideModel: {model}", text)
    assert replaced == 1, "expected exactly one Chat node with overrideModel"
    path = folder / f"{model}.rivet-project"
    path.write_text(text, encoding="utf-8")
    return path


def one_run(model: str, project: Path, cache_file: Path) -> dict:
    started = time.perf_counter()
    try:
        record, statement, checks = extract_and_check(TEXT, cache_file, refresh=True, project_file=project)
    except rivet.RivetError as error:
        return {"model": model, "error": str(error)[-300:]}
    return {
        "model": model,
        "seconds": round(time.perf_counter() - started, 1),
        "attempts": record["attempts"],
        "accepted": all(c.passed for c in checks),
        "wrong_fields": differences(GOLDEN, statement.model_dump()),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--models", nargs="+", default=["gpt-4.1", "gpt-4.1-mini"])
    parser.add_argument("--runs", type=int, default=5)
    args = parser.parse_args()

    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        jobs = [(m, project_with_model(m, folder), folder / f"{m}_{i}.json")
                for m in args.models for i in range(args.runs)]
        with ThreadPoolExecutor(max_workers=5) as pool:
            results = list(pool.map(lambda job: one_run(*job), jobs))

    print(f"{'model':<14}{'first try':>10}{'accepted':>10}{'exact':>8}{'unnoticed':>11}{'tokens/run':>12}{'s/run':>7}")
    for model in args.models:
        runs = [r for r in results if r["model"] == model and "error" not in r]
        n = len(runs) or 1
        first = sum(1 for r in runs if not r["attempts"][0]["failed_checks"])
        accepted = sum(1 for r in runs if r["accepted"])
        exact = sum(1 for r in runs if r["accepted"] and not r["wrong_fields"])
        unnoticed = sum(1 for r in runs if r["accepted"] and r["wrong_fields"])
        tokens = sum(a["tokens"]["total_tokens"] or 0 for r in runs for a in r["attempts"]) / n
        seconds = sum(r["seconds"] for r in runs) / n
        errors = sum(1 for r in results if r["model"] == model and "error" in r)
        print(f"{model:<14}{first:>6}/{len(runs):<3}{accepted:>6}/{len(runs):<3}{exact:>4}/{len(runs):<3}"
              f"{unnoticed:>7}    {tokens:>8.0f}{seconds:>7.1f}" + (f"  ({errors} errors)" if errors else ""))

    out = ROOT / "output" / "eval" / f"extraction_{datetime.now():%Y%m%d_%H%M%S}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"details: {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
