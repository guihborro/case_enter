"""Measure how reliably each model chooses a plan within the candidates, in several situations.

Runs step 5 several times per model and per scenario, exactly as run.py does
(first attempt and, if a check fails, one correction attempt), and counts:
  - first try: plans that passed every check on the first attempt;
  - accepted:  plans that passed every check after at most two attempts;
  - distinct:  how many different accepted plans (same moves and amounts = same plan).
There is no golden plan: choosing is judgment. The checks guarantee the limits;
this measures how often the model needs the correction, in which situations,
and how stable it is.

The scenarios are the two clients' real candidates and three changed copies,
each one a situation the real month does not show. Only the candidate list and
the research labels change, so every number the checks use stays consistent:
  - albert, beatriz: the real month;
  - albert_no_reductions: no profile limit to fix, only idle cash to invest;
  - albert_stocks_favorable: the research favors only stocks while fixed income and
    multimarket are below their bands (does the model follow the research or the bands?);
  - beatriz_small_budget: no reduction, so only R$ 12,900 of idle cash for a class
    below its band.

    python scripts/eval_recommend.py --models gpt-4.1 --runs 3
    python scripts/eval_recommend.py --models gpt-4.1 --runs 3 --scenarios albert_stocks_favorable

Needs output/<client>/2025-05/candidates.json and output/_monthly/2025-05/macro_view.json
(run run.py first). The project file is copied with only the model changed.
"""

import copy
import sys
from collections.abc import Callable
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # run as a script from any folder

from src.files import read_json  # noqa: E402
from src.llm import evaluation  # noqa: E402
from src.paths import ROOT, client_output_dir, monthly_output_dir  # noqa: E402
from src.recommend.plan import GRAPH, choose_and_check  # noqa: E402
from src.recommend.plan_checks import allocation_after, priced_moves  # noqa: E402
from src.research.macro_schema import MacroView  # noqa: E402

MACRO = MacroView.model_validate(read_json(monthly_output_dir("2025-05") / "macro_view.json"))


def _client(name: str) -> dict:
    """A client's real candidates for May 2025."""
    return read_json(client_output_dir(name, "2025-05") / "candidates.json")


def _without_reductions(candidates: dict) -> dict:
    """The same month with no reduce candidate: only idle cash to invest."""
    changed = copy.deepcopy(candidates)
    changed["candidates"] = [c for c in changed["candidates"] if c["action"] != "reduce"]
    return changed


def _stocks_favorable(candidates: dict) -> dict:
    """The research favors only stocks; every other purchase becomes neutral."""
    changed = copy.deepcopy(candidates)
    for c in changed["candidates"]:
        if c["action"] == "buy":
            c["research"] = "favorable" if c["asset_class"] == "equity" else "neutral"
    return changed


SCENARIOS: dict[str, Callable[[], dict]] = {
    "albert": lambda: _client("albert"),
    "beatriz": lambda: _client("beatriz"),
    "albert_no_reductions": lambda: _without_reductions(_client("albert")),
    "albert_stocks_favorable": lambda: _stocks_favorable(_client("albert")),
    "beatriz_small_budget": lambda: _without_reductions(_client("beatriz")),
}


def one_run(candidates: dict, project: Path, cache_file: Path) -> dict:
    """Choose a plan once; keep its moves and amounts to count the different plans."""
    record, plan, checks = choose_and_check(candidates, MACRO, cache_file, refresh=True, project_file=project)
    accepted = all(c.passed for c in checks)
    moves = priced_moves(plan, candidates) if accepted else []
    return {
        "attempts": record["attempts"],
        "accepted": accepted,
        "plan": sorted((m["candidate_id"], m["asset"][:22], m["amount_brl"]) for m in moves),
        "cash_after_pct": allocation_after(candidates, moves)["cash"]["after_pct"] if accepted else None,
        "answer": record["answer"],
    }


def main() -> None:
    """Run the evaluation and print, per scenario, one line per model and then each plan."""
    parser_args = evaluation.parse_args(
        "Measure how reliably each model chooses a plan, in several situations.", list(SCENARIOS)
    )
    for name in parser_args.scenarios:
        candidates = SCENARIOS[name]()
        results = evaluation.run_models(
            GRAPH,
            parser_args.models,
            parser_args.runs,
            lambda project, cache_file, c=candidates: one_run(c, project, cache_file),
        )
        print(f"\n== {name}")
        print(evaluation.header_line(f"{'distinct':>10}"))
        for model in parser_args.models:
            runs = evaluation.finished_runs(results, model)
            distinct = len({tuple(map(tuple, r["plan"])) for r in runs if r["accepted"]})
            print(evaluation.summary_line(model, evaluation.model_stats(results, model), f"{distinct:>10}"))
            for r in runs:
                failed_first = [c["name"] for c in r["attempts"][0]["failed_checks"]]
                print(
                    f"    {'accepted' if r['accepted'] else 'REJECTED'}  {r['plan']}  "
                    f"first-try failures: {failed_first or '-'}"
                )
        print(f"details: {evaluation.save_details(f'recommend_{name}', results).relative_to(ROOT)}")


if __name__ == "__main__":
    main()
