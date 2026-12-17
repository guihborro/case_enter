"""Amounts and checks for the plan the LLM chose within the candidates (step 5).

Code turns the plan into amounts: the month's purchase budget is the cash above
its band plus the reductions, up to the monthly limit (R4), rounded down to
R$ 100; each purchase gets its share of it, rounded down to R$ 100, and the
rounding remainder goes to the largest purchase. So purchases always add up to
the budget, are paid for, and stay within the monthly limit.

The plan is trusted only if:
  - it fits the schema;
  - it has from 1 to 5 moves;
  - every move is a candidate of the right kind (reduce or buy), chosen once;
  - every reduction code asked for is in the plan: each one is a profile limit the
    portfolio breaks (the LLM chooses how much, not whether);
  - each reduction is a multiple of R$ 100; each amount is between the candidate's
    minimum and maximum; the purchase shares add up to 100%;
  - no asset class ends further from its band than it is now (money taken from a
    class below its band must go back to it). The one exception: when the
    profile's rules leave nothing to buy, the reductions still go, since they
    fix a risk limit, and their money waits in cash. The advisor cannot cause
    this: while there is money to invest, a purchase always stays
    (src/rules/candidates.py, advisor_limits);
  - the summary and the rationales have no numbers: every number in the letter
    comes from code, and amounts are fields, not text.
"""

import re

from pydantic import ValidationError

from src.qa.check import Check
from src.recommend.plan_schema import Plan

MAX_MOVES = 5
ROUND_TO_BRL = 100
MONEY_TOLERANCE = 0.01  # one cent
BAND_TOLERANCE_PP = 0.005
CLASSES = ["fixed_income", "multimarket", "equity", "cash"]


def _round_down(value: float) -> float:
    """Round down to a multiple of R$ 100: suggested amounts are round numbers."""
    return ROUND_TO_BRL * (value // ROUND_TO_BRL)


def purchase_budget(candidates: dict, reductions: float) -> float:
    """Cash above its band plus reductions, up to the monthly limit, rounded down to R$ 100."""
    limits = candidates["limits"]
    return _round_down(min(limits["monthly_turnover_max_brl"], limits["deployable_cash_brl"] + reductions))


def priced_moves(plan: Plan, candidates: dict) -> list[dict]:
    """The plan's moves with the candidate's data and the amount in BRL computed by code."""
    by_id = {c["id"]: c for c in candidates["candidates"]}
    reductions = [
        {
            **by_id[r.candidate_id],
            "candidate_id": r.candidate_id,
            "amount_brl": r.amount_brl,
            "share_pct": None,
            "rationale": r.rationale,
        }
        for r in plan.reductions
        if r.candidate_id in by_id
    ]
    budget = purchase_budget(candidates, sum(r["amount_brl"] for r in reductions))
    purchases = [
        {
            **by_id[p.candidate_id],
            "candidate_id": p.candidate_id,
            "amount_brl": _round_down(budget * p.share_pct / 100),
            "share_pct": p.share_pct,
            "rationale": p.rationale,
        }
        for p in plan.purchases
        if p.candidate_id in by_id
    ]
    if purchases:  # the rounding remainder goes to the largest purchase
        largest = max(purchases, key=lambda p: p["share_pct"])
        largest["amount_brl"] += budget - sum(p["amount_brl"] for p in purchases)
    return reductions + purchases


def class_values_after(candidates: dict, moves: list[dict]) -> dict[str, float]:
    """Class values (BRL) after the moves. A purchase is paid from cash; a reduction goes to cash."""
    values = {name: candidates["bands"][name]["value"] for name in CLASSES}
    for move in moves:
        sign = 1 if move["action"] == "buy" else -1
        values[move["asset_class"]] += sign * move["amount_brl"]
        values["cash"] -= sign * move["amount_brl"]
    return values


def distance_to_band(share_pct: float, band: list[float]) -> float:
    """How far a share is outside its band, in percentage points (0 inside it)."""
    low, high = band
    return max(low - share_pct, share_pct - high, 0.0)


def allocation_after(candidates: dict, moves: list[dict]) -> dict:
    """Each class before and after the moves, with its band and its distance to it."""
    after = class_values_after(candidates, moves)
    equity = sum(after.values())
    result = {}
    for name in CLASSES:
        band = candidates["bands"][name]
        share_after = 100 * after[name] / equity
        result[name] = {
            "before_pct": band["share_of_equity_pct"],
            "after_pct": round(share_after, 2),
            "band_pct": band["band_pct"],
            "distance_before_pp": round(distance_to_band(band["share_of_equity_pct"], band["band_pct"]), 2),
            "distance_after_pp": round(distance_to_band(share_after, band["band_pct"]), 2),
        }
    return result


def schema_check(answer: dict) -> tuple[Plan | None, Check]:
    """Parse the answer; a schema error becomes a failed check the model can read."""
    try:
        return Plan.model_validate(answer), Check("answer fits the schema", True, "")
    except ValidationError as error:
        problems = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in error.errors())
        return None, Check("answer fits the schema", False, problems)


def plan_checks(plan: Plan, candidates: dict) -> list[Check]:
    """Every rule of the plan: candidates, limits, the reductions asked for, shares, bands, text."""
    by_id = {c["id"]: c for c in candidates["candidates"]}
    chosen = [(r.candidate_id, "reduce") for r in plan.reductions] + [(p.candidate_id, "buy") for p in plan.purchases]
    ids = [i for i, _ in chosen]
    repeated = sorted({i for i in ids if ids.count(i) > 1})
    asked = [c for c in candidates["candidates"] if c["action"] == "reduce"]
    missing = [f"{c['id']} {c['asset']}" for c in asked if c["id"] not in ids]

    checks = [
        Check(f"from 1 to {MAX_MOVES} moves", 1 <= len(chosen) <= MAX_MOVES, f"{len(chosen)} moves"),
        Check("each candidate chosen at most once", not repeated, f"repeated: {repeated or 'none'}"),
        Check("every reduction code asked for is in the plan", not missing, f"missing: {missing or 'none'}"),
    ]
    for candidate_id, kind in chosen:
        candidate = by_id.get(candidate_id)
        found = f"{candidate['action']} {candidate['asset']}" if candidate else "not a candidate"
        checks.append(
            Check(
                f"{candidate_id}: is a {kind} candidate",
                candidate is not None and candidate["action"] == kind,
                f"{candidate_id} is {found}",
            )
        )
    for r in plan.reductions:
        checks.append(
            Check(
                f"{r.candidate_id}: amount is a multiple of R$ {ROUND_TO_BRL}",
                r.amount_brl % ROUND_TO_BRL == 0,
                f"{r.amount_brl:,.2f}",
            )
        )
    if plan.purchases:
        total_share = sum(p.share_pct for p in plan.purchases)
        checks.append(Check("purchase shares add up to 100%", total_share == 100, f"{total_share}%"))

    moves = priced_moves(plan, candidates)
    reductions = sum(m["amount_brl"] for m in moves if m["action"] == "reduce")
    budget = purchase_budget(candidates, reductions)
    for m in moves:
        how = (
            f"share {m['share_pct']}% of the budget {budget:,.2f} = {m['amount_brl']:,.2f}"
            if m["share_pct"] is not None
            else f"{m['amount_brl']:,.2f}"
        )
        checks.append(
            Check(
                f"{m['candidate_id']}: amount between the candidate's minimum and maximum",
                m["min_brl"] - MONEY_TOLERANCE <= m["amount_brl"] <= m["max_brl"] + MONEY_TOLERANCE,
                f"{how} for {m['asset']} (min {m['min_brl']:,.2f}, max {m['max_brl']:,.2f})",
            )
        )

    nothing_to_buy = not any(c["action"] == "buy" for c in candidates["candidates"])
    for name, row in allocation_after(candidates, moves).items():
        checks.append(
            Check(
                f"{name}: not further from its band",
                nothing_to_buy or row["distance_after_pp"] <= row["distance_before_pp"] + BAND_TOLERANCE_PP,
                f"{row['before_pct']:.2f}% -> {row['after_pct']:.2f}% "
                f"(band {row['band_pct'][0]}-{row['band_pct'][1]}%)"
                + ("; no purchase is left to choose, so the money waits in cash" if nothing_to_buy else ""),
            )
        )

    texts = (
        [("summary", plan.summary)]
        + [(f"{r.candidate_id} rationale", r.rationale) for r in plan.reductions]
        + [(f"{p.candidate_id} rationale", p.rationale) for p in plan.purchases]
    )
    with_numbers = [label for label, text in texts if re.search(r"\d", text)]
    checks.append(
        Check("no numbers in the summary and rationales", not with_numbers, f"with numbers: {with_numbers or 'none'}")
    )
    return checks


def run_all_checks(answer: dict, candidates: dict) -> tuple[Plan | None, list[Check]]:
    """Schema first; then every plan check, so the model sees all failures at once."""
    plan, schema = schema_check(answer)
    if plan is None:
        return None, [schema]
    return plan, [schema] + plan_checks(plan, candidates)
