"""Measure how reliably each model chooses a plan within the candidates.

Runs step 5 several times per model on Albert's candidates, exactly as run.py
does (first attempt and, if a check fails, one correction attempt), and counts:
  - first try: plans that passed every check on the first attempt;
  - accepted:  plans that passed every check after at most two attempts;
  - distinct:  how many different accepted plans (same moves and amounts = same plan).
There is no golden plan: choosing is judgment. The checks guarantee the limits;
this measures how often the model needs the correction and how stable it is.

    python scripts/eval_recommend.py --models gpt-4.1 gpt-4.1-mini --runs 5

Needs output/albert/2025-05/candidates.json and output/_monthly/2025-05/macro_view.json
(run run.py first). The project file is copied with only the model changed.
"""

import argparse
import json
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.llm import rivet  # noqa: E402
from src.recommend.plan import GRAPH, choose_and_check  # noqa: E402
from src.recommend.plan_checks import allocation_after, priced_moves  # noqa: E402
from src.research.macro_schema import MacroView  # noqa: E402

CANDIDATES = json.loads((ROOT / "output/albert/2025-05/candidates.json").read_text(encoding="utf-8"))
MACRO = MacroView.model_validate_json((ROOT / "output/_monthly/2025-05/macro_view.json").read_text(encoding="utf-8"))


def one_run(model: str, project: Path, cache_file: Path) -> dict:
    started = time.perf_counter()
    try:
        record, plan, checks = choose_and_check(CANDIDATES, MACRO, cache_file, refresh=True, project_file=project)
    except rivet.RivetError as error:
        return {"model": model, "error": str(error)[-300:]}
    accepted = all(c.passed for c in checks)
    moves = priced_moves(plan, CANDIDATES) if accepted else []
    return {
        "model": model,
        "seconds": round(time.perf_counter() - started, 1),
        "attempts": record["attempts"],
        "accepted": accepted,
        "plan": sorted((m["candidate_id"], m["amount_brl"]) for m in moves),
        "cash_after_pct": allocation_after(CANDIDATES, moves)["cash"]["after_pct"] if accepted else None,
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

    print(f"{'model':<14}{'first try':>10}{'accepted':>10}{'distinct':>10}{'tokens/run':>12}{'s/run':>7}")
    for model in args.models:
        runs = [r for r in results if r["model"] == model and "error" not in r]
        n = len(runs) or 1
        first = sum(1 for r in runs if not r["attempts"][0]["failed_checks"])
        accepted = [r for r in runs if r["accepted"]]
        distinct = len({tuple(map(tuple, r["plan"])) for r in accepted})
        tokens = sum(a["tokens"]["total_tokens"] or 0 for r in runs for a in r["attempts"]) / n
        seconds = sum(r["seconds"] for r in runs) / n
        errors = sum(1 for r in results if r["model"] == model and "error" in r)
        print(f"{model:<14}{first:>6}/{len(runs):<3}{len(accepted):>6}/{len(runs):<3}{distinct:>10}"
              f"{tokens:>12.0f}{seconds:>7.1f}" + (f"  ({errors} errors)" if errors else ""))
        for r in runs:
            failed_first = [c["name"] for c in r["attempts"][0]["failed_checks"]]
            print(f"    {'accepted' if r['accepted'] else 'REJECTED'}  {r['plan']}  first-try failures: {failed_first or '-'}")

    out = ROOT / "output" / "eval" / f"recommend_{datetime.now():%Y%m%d_%H%M%S}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"details: {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
