"""Step 5: candidates.json -> recommendations.json.

Code has already decided what is allowed: the candidates, each with a minimum
and a maximum in BRL (step 4). The LLM (Rivet graph 'recommend') chooses the
plan: which candidates, how much to reduce, how to split the purchases, with
one sentence each. Code computes the purchase amounts (plan_checks.py).
plan_checks.py decides whether we trust it, with the pattern every LLM step
follows (src/llm/checked_call.py). The answer is cached in recommendations_llm.json.

The items to review (a large drop, outside the profile, a matured bond) are not
the LLM's: they go to the advisor exactly as code wrote them.
"""

import json
from pathlib import Path

from pydantic import BaseModel

from src.llm import rivet
from src.llm.checked_call import call_with_checks, write_json
from src.qa.check import Check, failed
from src.recommend.plan_checks import allocation_after, priced_moves, purchase_budget, run_all_checks
from src.recommend.plan_schema import Plan

GRAPH = "recommend"
CANDIDATE_FIELDS = ("id", "action", "asset", "asset_class", "min_brl", "max_brl", "reasons", "research",
                    "description")


class PlanRejected(Exception):
    def __init__(self, failures: list[Check], report: Path):
        self.failures = failures
        self.report = report
        super().__init__(f"{len(failures)} plan check(s) failed; see {report}")


def response_schema() -> dict:
    """JSON schema sent to the model to force this exact structure."""
    return Plan.model_json_schema()


def brief(candidates: dict, macro: BaseModel | None) -> dict:
    """What the LLM sees: the allocation against the bands, the limits, the macro
    view and the candidates. No name, no statement: only what the choice needs."""
    limits = candidates["limits"]
    return {
        "profile": candidates["profile"]["label"],
        "reference_date": candidates["reference_date"],
        "equity_brl": round(sum(b["value"] for b in candidates["bands"].values()), 2),
        "allocation": [{"asset_class": name, "value_brl": b["value"], "share_of_equity_pct": b["share_of_equity_pct"],
                        "band_pct": b["band_pct"], "status": b["status"], "gap_to_floor_brl": b["gap_to_floor_brl"],
                        "room_to_ceiling_brl": b["room_to_ceiling_brl"], "excess_brl": b["excess_brl"]}
                       for name, b in candidates["bands"].items()],
        "limits": {"monthly_purchase_limit_brl": limits["monthly_turnover_max_brl"],
                   "cash_above_band_brl": limits["deployable_cash_brl"],
                   "reductions_reinvestable_this_month_brl":
                       round(max(0.0, limits["monthly_turnover_max_brl"] - limits["deployable_cash_brl"]), 2),
                   "min_ticket_brl": limits["min_ticket_brl"]},
        "macro_view": [{"theme": t.theme, "direction": t.direction, "summary": t.summary}
                       for t in macro.themes] if macro else [],
        "candidates": [{k: c[k] for k in CANDIDATE_FIELDS} for c in candidates["candidates"]],
    }


def feedback(previous: dict | None, failures: list[Check]) -> str:
    """What the model reads on a new attempt: its last answer and the checks it failed."""
    if not failures:
        return ""
    lines = "\n".join(f"- {c.name}: {c.detail}" for c in failures)
    return (
        "\nYour previous plan failed the checks below. Change only what is needed to pass them, "
        "and keep the rest of the plan. Return the full plan.\n"
        f"Failed checks:\n{lines}\n"
        f"<previous_plan>\n{json.dumps(previous, ensure_ascii=False)}\n</previous_plan>\n"
    )


def choose_and_check(candidates: dict, macro: BaseModel | None, cache_file: Path, refresh: bool = False,
                     project_file: Path = rivet.PROJECT_FILE) -> tuple[dict, Plan | None, list[Check]]:
    inputs = {"brief": json.dumps(brief(candidates, macro), ensure_ascii=False, indent=1),
              "response_schema": response_schema()}
    return call_with_checks(GRAPH, inputs, "plan", lambda answer: run_all_checks(answer, candidates),
                            feedback, cache_file, refresh, project_file)


def build_recommendations(candidates_file: Path, macro: BaseModel | None, out_dir: Path,
                          refresh: bool = False) -> Path:
    """Write out_dir/recommendations.json, or raise PlanRejected with the failed checks."""
    candidates = json.loads(candidates_file.read_text(encoding="utf-8"))
    out, rejected = out_dir / "recommendations.json", out_dir / "recommendations_rejected.json"

    if not candidates["candidates"]:  # nothing allowed to suggest: no LLM call
        record, plan, checks = None, Plan(summary="No move is allowed this month.", reductions=[], purchases=[]), []
    else:
        record, plan, checks = choose_and_check(candidates, macro, out_dir / "recommendations_llm.json", refresh)

    failures = failed(checks)
    if failures:
        out.unlink(missing_ok=True)  # never leave an older plan that looks current
        write_json(rejected, {"failed_checks": [c.as_dict() for c in failures], "answer": record["answer"]})
        raise PlanRejected(failures, rejected)

    moves = priced_moves(plan, candidates)
    reductions = sum(m["amount_brl"] for m in moves if m["action"] == "reduce")
    result = {
        "reference_date": candidates["reference_date"],
        "profile": candidates["profile"],
        "llm": {"graph": GRAPH, "created_at": record["created_at"], "attempts": record["attempts"]} if record else None,
        "checks": {"passed": len(checks), "failed": 0, "details": [c.as_dict() for c in checks]},
        "summary": plan.summary,
        "moves": [{k: m[k] for k in ("candidate_id", "action", "asset", "asset_class", "amount_brl", "share_pct",
                                     "rationale", "reasons", "research", "description")} for m in moves],
        "totals": {"purchase_budget_brl": purchase_budget(candidates, reductions),
                   "purchases_brl": sum(m["amount_brl"] for m in moves if m["action"] == "buy"),
                   "reductions_brl": reductions,
                   "monthly_limit_brl": candidates["limits"]["monthly_turnover_max_brl"],
                   "cash_above_band_brl": candidates["limits"]["deployable_cash_brl"]},
        "allocation_after": allocation_after(candidates, moves),
        "reviews": candidates["reviews"],
    }
    rejected.unlink(missing_ok=True)
    write_json(out, result)
    return out
