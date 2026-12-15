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

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # run as a script from any folder

from src.files import read_json  # noqa: E402
from src.llm import evaluation  # noqa: E402
from src.paths import ROOT, client_output_dir, monthly_output_dir  # noqa: E402
from src.recommend.plan import GRAPH, choose_and_check  # noqa: E402
from src.recommend.plan_checks import allocation_after, priced_moves  # noqa: E402
from src.research.macro_schema import MacroView  # noqa: E402

CANDIDATES = read_json(client_output_dir("albert", "2025-05") / "candidates.json")
MACRO = MacroView.model_validate(read_json(monthly_output_dir("2025-05") / "macro_view.json"))


def one_run(project: Path, cache_file: Path) -> dict:
    """Choose a plan once; keep its moves and amounts to count the different plans."""
    record, plan, checks = choose_and_check(CANDIDATES, MACRO, cache_file, refresh=True, project_file=project)
    accepted = all(c.passed for c in checks)
    moves = priced_moves(plan, CANDIDATES) if accepted else []
    return {
        "attempts": record["attempts"],
        "accepted": accepted,
        "plan": sorted((m["candidate_id"], m["amount_brl"]) for m in moves),
        "cash_after_pct": allocation_after(CANDIDATES, moves)["cash"]["after_pct"] if accepted else None,
        "answer": record["answer"],
    }


def main() -> None:
    """Run the evaluation and print one line per model, then each plan."""
    args = evaluation.parse_args("Measure how reliably each model chooses a plan within the candidates.")
    results = evaluation.run_models(GRAPH, args.models, args.runs, one_run)
    print(evaluation.header_line(f"{'distinct':>10}"))
    for model in args.models:
        runs = evaluation.finished_runs(results, model)
        distinct = len({tuple(map(tuple, r["plan"])) for r in runs if r["accepted"]})
        print(evaluation.summary_line(model, evaluation.model_stats(results, model), f"{distinct:>10}"))
        for r in runs:
            failed_first = [c["name"] for c in r["attempts"][0]["failed_checks"]]
            print(
                f"    {'accepted' if r['accepted'] else 'REJECTED'}  {r['plan']}  "
                f"first-try failures: {failed_first or '-'}"
            )
    print(f"details: {evaluation.save_details('recommend', results).relative_to(ROOT)}")


if __name__ == "__main__":
    main()
