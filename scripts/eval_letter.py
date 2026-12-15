"""Measure how reliably each model writes a letter that passes every check.

Runs step 6 several times per model on Albert's data, exactly as run.py does
(first attempt and, if a check fails, one correction attempt), and counts:
  - first try: letters that passed every check on the first attempt;
  - accepted:  letters that passed every check after at most two attempts;
  - which checks failed on the first attempt, and the length of the letter.
There is no golden letter: writing is judgment. The checks guarantee the numbers,
names and rules; reading the letters (saved in the details file) judges the rest.

    python scripts/eval_letter.py --models gpt-4.1 gpt-4.1-mini --runs 5

Needs the outputs of run.py for albert on 2025-05-07. The project file is copied
with only the model changed.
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

from src.letter.compose import plain_text  # noqa: E402
from src.letter.letter import GRAPH, prepare, write_and_check  # noqa: E402
from src.llm import rivet  # noqa: E402
from src.research.macro_schema import MacroView  # noqa: E402

OUT_DIR = ROOT / "output/albert/2025-05"
MACRO = MacroView.model_validate_json((ROOT / "output/_monthly/2025-05/macro_view.json").read_text(encoding="utf-8"))
CTX, INPUTS, ASSEMBLE, _ = prepare(OUT_DIR, MACRO)


def one_run(model: str, project: Path, cache_file: Path) -> dict:
    started = time.perf_counter()
    try:
        record, letter, checks = write_and_check(CTX, INPUTS, ASSEMBLE, cache_file, refresh=True,
                                                 project_file=project)
    except rivet.RivetError as error:
        return {"model": model, "error": str(error)[-300:]}
    accepted = all(c.passed for c in checks)
    text = plain_text(ASSEMBLE(letter)) if letter else ""
    return {
        "model": model,
        "seconds": round(time.perf_counter() - started, 1),
        "attempts": record["attempts"],
        "accepted": accepted,
        "words": len(" ".join(record["answer"].values()).split()) if isinstance(record["answer"], dict) else None,
        "last_failures": [c.name for c in checks if not c.passed],
        "text": text,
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

    print(f"{'model':<14}{'first try':>10}{'accepted':>10}{'words':>8}{'tokens/run':>12}{'s/run':>7}")
    for model in args.models:
        runs = [r for r in results if r["model"] == model and "error" not in r]
        n = len(runs) or 1
        first = sum(1 for r in runs if not r["attempts"][0]["failed_checks"])
        accepted = sum(1 for r in runs if r["accepted"])
        words = sum(r["words"] or 0 for r in runs) / n
        tokens = sum(a["tokens"]["total_tokens"] or 0 for r in runs for a in r["attempts"]) / n
        seconds = sum(r["seconds"] for r in runs) / n
        errors = sum(1 for r in results if r["model"] == model and "error" in r)
        print(f"{model:<14}{first:>6}/{len(runs):<3}{accepted:>6}/{len(runs):<3}{words:>8.0f}{tokens:>12.0f}"
              f"{seconds:>7.1f}" + (f"  ({errors} errors)" if errors else ""))
        first_failures = Counter(c["name"] for r in runs for c in r["attempts"][0]["failed_checks"])
        for name, count in first_failures.most_common():
            print(f"    first try failed {count}x: {name}")
        for r in runs:
            if not r["accepted"]:
                print(f"    REJECTED after 2 attempts: {r['last_failures']}")

    out = ROOT / "output" / "eval" / f"letter_{datetime.now():%Y%m%d_%H%M%S}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"details: {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
