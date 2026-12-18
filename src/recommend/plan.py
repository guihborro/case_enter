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

from src.files import read_json
from src.llm import rivet
from src.llm.checked_call import StepRejected, call_with_checks, llm_summary, retry_feedback
from src.qa.check import Check, save_step_result
from src.recommend.plan_checks import (
    MAX_MOVES,
    allocation_after,
    expected_budget,
    limits_after_plan,
    priced_moves,
    purchase_budget,
    reinvestable_rounded,
    run_all_checks,
    share_range,
)
from src.recommend.plan_schema import Plan
from src.research.macro_schema import MacroView

GRAPH = "recommend"
CANDIDATE_FIELDS = ("id", "action", "asset", "asset_class", "min_brl", "max_brl", "reasons", "research", "description")
# What the research says about an asset, by the rules of config/research_mapping.yaml.
RESEARCH_FIELDS = ("rule", "theme", "direction", "effect", "why", "quote")
RETRY_ADVICE = (
    "Change only what is needed to pass them, keep the rest of the plan, and check the new plan against "
    "every rule again: a fix must not break another rule (at most 5 moves, shares add up to 100)."
)
MOVE_FIELDS = (
    "candidate_id",
    "action",
    "asset",
    "asset_class",
    "amount_brl",
    "share_pct",
    "rationale",
    "reasons",
    "research",
    "description",
    "product",
    "research_behind",
)


class PlanRejected(StepRejected):
    """The plan failed its checks twice."""

    step = "plan"


def research_behind(candidate: dict, candidates: dict) -> list[dict]:
    """The research rules behind a candidate's research label, each with its theme and quote.

    Code knows them already (step 4 applied config/research_mapping.yaml to each asset),
    so the 'why' of a move is traceable to a sentence of the XP report without asking
    the LLM: a holding by its research lens, a product of the buy list by its row.
    """
    rows = candidates["holdings"] if candidate["source"] == "holding" else candidates["universe"]
    row = next(r for r in rows if r["asset"] == candidate["asset"])
    research = row["lenses"]["research"] if "lenses" in row else row["research"]
    rules = {r["id"]: r for r in candidates["research"].get("active_rules", [])}
    behind = []
    for detail in research.get("detail", []):  # "M3: private_credit unfavorable"
        rule_id, segment_effect = detail.split(": ")
        r = rules[rule_id]
        behind.append(
            {
                "rule": rule_id,
                "theme": r["when"]["theme"],
                "direction": r["when"]["direction"],
                "effect": segment_effect.split()[-1],
                "why": r["why"],
                "quote": r["evidence"],
            }
        )
    return behind


def response_schema() -> dict:
    """JSON schema sent to the model to force this exact structure."""
    return Plan.model_json_schema()


def brief(candidates: dict, macro: MacroView | None) -> dict:
    """What the LLM sees: the allocation against the bands, the limits, the macro
    view and the candidates. No name, no statement: only what the choice needs."""
    limits = candidates["limits"]
    equity = sum(b["value"] for b in candidates["bands"].values())
    budget = expected_budget(candidates)
    return {
        "profile": candidates["profile"]["label"],
        "reference_date": candidates["reference_date"],
        "equity_brl": round(equity, 2),
        "allocation": [
            {
                "asset_class": name,
                "value_brl": b["value"],
                "share_of_equity_pct": b["share_of_equity_pct"],
                "band_pct": b["band_pct"],
                "status": b["status"],
                "gap_to_floor_brl": b["gap_to_floor_brl"],
                "room_to_ceiling_brl": b["room_to_ceiling_brl"],
                "excess_brl": b["excess_brl"],
                # The middle of the band: where rebalancing aims once every class is inside its band.
                "band_middle_pct": sum(b["band_pct"]) / 2,
                "gap_to_middle_brl": round(max(0.0, sum(b["band_pct"]) / 200 * equity - b["value"]), 2),
            }
            for name, b in candidates["bands"].items()
        ],
        "limits": {
            "monthly_purchase_limit_brl": limits["monthly_turnover_max_brl"],
            "cash_above_band_brl": limits["deployable_cash_brl"],
            # Rounded down to R$ 100 by code: the model split the exact R$ 22,042.08 into
            # R$ 13,000 + R$ 9,042 and missed the R$ 100 steps, twice (scripts/eval_recommend.py).
            "reductions_reinvestable_this_month_brl": reinvestable_rounded(candidates),
            # Every reduction stays, so the purchases get what is left of the 5 moves: a number
            # the model kept missing when it had to count (6 moves, in Albert's scenarios).
            "max_purchases": max(0, MAX_MOVES - sum(c["action"] == "reduce" for c in candidates["candidates"])),
            # The budget is fixed once the reductions use what the month allows, so code gives each
            # purchase its share range: dividing max_brl by the budget was the model's last error.
            "purchase_budget_brl": budget,
            "min_ticket_brl": limits["min_ticket_brl"],
        },
        "macro_view": [{"theme": t.theme, "direction": t.direction, "summary": t.summary} for t in macro.themes]
        if macro
        else [],
        "candidates": [
            {
                **{k: c[k] for k in CANDIDATE_FIELDS},
                **(
                    dict(zip(("min_share_pct", "max_share_pct"), share_range(c, candidates, budget), strict=True))
                    if c["action"] == "buy"
                    else {}
                ),
                "research_why": [f"{b['effect']}: {b['why']}" for b in research_behind(c, candidates)],
            }
            for c in candidates["candidates"]
        ],
    }


def feedback(previous: dict | None, failures: list[Check]) -> str:
    """Text for the graph's 'feedback' input; see checked_call.retry_feedback."""
    return retry_feedback(previous, failures, "plan", RETRY_ADVICE)


def choose_and_check(
    candidates: dict,
    macro: MacroView | None,
    cache_file: Path,
    refresh: bool = False,
    project_file: Path = rivet.PROJECT_FILE,
) -> tuple[dict, Plan | None, list[Check]]:
    """Ask the LLM for a plan (or reuse the cache) and check it.

    Returns:
        (record saved in the cache, parsed plan or None, checks).
    """
    inputs = {
        "brief": json.dumps(brief(candidates, macro), ensure_ascii=False, indent=1),
        "response_schema": response_schema(),
    }
    return call_with_checks(
        GRAPH,
        inputs,
        "plan",
        lambda answer: run_all_checks(answer, candidates),
        feedback,
        cache_file,
        refresh,
        project_file,
    )


def build_recommendations(candidates_file: Path, macro: MacroView | None, out_dir: Path, refresh: bool = False) -> Path:
    """Choose the month's plan and write out_dir/recommendations.json.

    With no candidate there is nothing to choose, and no LLM call.

    Args:
        candidates_file: candidates.json of the profile rules step.
        macro: the month's macro view (None if there is none).
        out_dir: the client's output folder for the month.
        refresh: ask the LLM again even if a cached answer exists.

    Raises:
        PlanRejected: the plan failed its checks twice (recommendations_rejected.json says which).
    """
    candidates = read_json(candidates_file)
    if not candidates["candidates"]:
        no_move = Plan(analysis="No candidate.", summary="No move is allowed this month.", reductions=[], purchases=[])
        record, plan, checks = None, no_move, []
    else:
        record, plan, checks = choose_and_check(candidates, macro, out_dir / "recommendations_llm.json", refresh)

    result = {}
    if all(c.passed for c in checks):
        result = plan_result(candidates, plan, checks, record)
    return save_step_result(
        out_dir / "recommendations.json", result, checks, {"answer": record["answer"] if record else None}, PlanRejected
    )


def plan_result(candidates: dict, plan: Plan, checks: list[Check], record: dict | None) -> dict:
    """recommendations.json: the plan with amounts computed by code, totals and the allocation after it."""
    moves = priced_moves(plan, candidates)
    by_id = {c["id"]: c for c in candidates["candidates"]}
    for m in moves:
        m["research_behind"] = research_behind(by_id[m["candidate_id"]], candidates)
    reductions = sum(m["amount_brl"] for m in moves if m["action"] == "reduce")
    return {
        "reference_date": candidates["reference_date"],
        "profile": candidates["profile"],
        "llm": llm_summary(record) if record else None,
        "checks": {"passed": len(checks), "failed": 0, "details": [c.as_dict() for c in checks]},
        "analysis": plan.analysis,
        "summary": plan.summary,
        "moves": [{k: m[k] for k in MOVE_FIELDS} for m in moves],
        "totals": {
            "purchase_budget_brl": purchase_budget(candidates, reductions),
            "purchases_brl": sum(m["amount_brl"] for m in moves if m["action"] == "buy"),
            "reductions_brl": reductions,
            "monthly_limit_brl": candidates["limits"]["monthly_turnover_max_brl"],
            "cash_above_band_brl": candidates["limits"]["deployable_cash_brl"],
        },
        "allocation_after": allocation_after(candidates, moves),
        # What the monthly limit leaves for the next letters (the change is gradual).
        "limits_after_plan": limits_after_plan(candidates, moves),
        "reviews": candidates["reviews"],
    }
