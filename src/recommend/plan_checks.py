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
  - the reductions use what the month allows: a profile limit is fixed as far as
    the monthly limit lets the money be reinvested (the LLM chooses how to split
    when the month does not allow it all, not whether to fix less);
  - each reduction is a multiple of R$ 100; each amount is between the candidate's
    minimum and maximum; the purchase shares add up to 100%;
  - classes below their band come first: each one with a buy candidate gets a
    purchase (while the budget pays one minimum ticket for each), and no money
    goes to a class inside its band while one below stays under its floor. A
    prompt rule alone would not hold this: studies of LLM investment advice find
    fixed product preferences that prompting barely changes (notes in
    docs/pipeline.md, step 5);
  - no purchase goes to a class above the middle of its band (after the plan's own
    reductions): the middle is the profile's target, and buying what is already
    above it is the opposite of rebalancing. Unless no class with a buy candidate
    is below its middle;
  - no product takes more than the profile's max_product_share_pct (60%, a hypothesis
    in config/profiles/) of the month's budget while its class offers another
    candidate with research as good (concentration in a few
    products is the bias LLM studies find most; the first run of the new prompt put
    79% of Albert's budget in one bond);
  - no asset class ends further from its band than it is now (money taken from a
    class below its band must go back to it). The one exception: when the
    profile's rules leave nothing to buy, the reductions still go, since they
    fix a risk limit, and their money waits in cash. The advisor cannot cause
    this: while there is money to invest, a purchase always stays
    (src/rules/candidates.py, advisor_limits);
  - the summary and the rationales have no numbers: every number in the letter
    comes from code, and amounts are fields, not text. A candidate's name is not a
    number: "Tesouro IPCA+ 2035" and "WEGE3" carry digits but are names (the scenario
    evaluation found the check rejecting them, scripts/eval_recommend.py).
"""

import math
import re

from pydantic import ValidationError

from src.qa.check import Check
from src.recommend.plan_schema import Plan

# A B3 ticker (four letters and a number: WEGE3, PETR4, TAEE11) is a name, not a number.
TICKER = re.compile(r"\b[A-Z]{4}\d{1,2}\b")
MAX_MOVES = 5
RESEARCH_RANK = {"favorable": 0, "neutral": 1, "unknown": 1, "mixed": 2, "unfavorable": 3}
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


def middle_check(candidates: dict, moves: list[dict]) -> Check:
    """No purchase in a class above the middle of its band, counted after the plan's reductions
    (Beatriz's PETR4 reduction brings stocks under their middle, so a stock may be bought)."""
    bands = candidates["bands"]
    equity = sum(b["value"] for b in bands.values())
    after_reductions = class_values_after(candidates, [m for m in moves if m["action"] == "reduce"])
    above = {
        name
        for name in CLASSES
        if name != "cash" and after_reductions[name] > sum(bands[name]["band_pct"]) / 200 * equity
    }
    offered = {c["asset_class"] for c in candidates["candidates"] if c["action"] == "buy"}
    bought = sorted({m["asset_class"] for m in moves if m["action"] == "buy" and m["asset_class"] in above})
    applies = bool(offered - above)
    return Check(
        "no purchase in a class above the middle of its band",
        not (applies and bought),
        f"above the middle after the reductions: {sorted(above) or 'none'}; bought there: {bought or 'none'}"
        + ("" if applies else "; every class with a candidate is above its middle, so the rule does not apply"),
    )


def priority_checks(candidates: dict, moves: list[dict], budget: float) -> list[Check]:
    """Classes below their band come first (the profile's bands are the target of every move).

    1. Each class below its band that has a buy candidate gets a purchase, when the
       budget pays one minimum ticket for each such class.
    2. No purchase goes to a class that is not below its band while a class below
       it stays under its floor after the plan.
    """
    bands = candidates["bands"]
    bought = {m["asset_class"] for m in moves if m["action"] == "buy"}
    offered = {c["asset_class"] for c in candidates["candidates"] if c["action"] == "buy"}
    below = [name for name in CLASSES if bands[name]["status"] == "below" and name in offered]
    if not below:
        return []
    enough = budget >= candidates["limits"]["min_ticket_brl"] * len(below)
    missing = [name for name in below if name not in bought]
    after = allocation_after(candidates, moves)
    still_below = [name for name in below if after[name]["after_pct"] < after[name]["band_pct"][0] - BAND_TOLERANCE_PP]
    elsewhere = sorted({m["asset_class"] for m in moves if m["action"] == "buy" and m["asset_class"] not in below})
    return [
        Check(
            "every class below its band gets a purchase",
            not enough or not missing,
            f"below their band: {below}; without a purchase: {missing or 'none'}"
            + ("" if enough else f"; the budget {budget:,.2f} does not pay one minimum ticket for each"),
        ),
        Check(
            "no money to a class inside its band while one below stays under its floor",
            not (still_below and elsewhere),
            f"still under the floor after the plan: {still_below or 'none'}; bought in other classes: "
            f"{elsewhere or 'none'}",
        ),
    ]


def reinvestable(candidates: dict) -> float:
    """Reductions this month's limit lets be reinvested: the monthly limit minus the idle cash."""
    limits = candidates["limits"]
    return max(0.0, limits["monthly_turnover_max_brl"] - limits["deployable_cash_brl"])


def reinvestable_rounded(candidates: dict) -> float:
    """The reinvestable limit in R$ 100 steps, as the model sees it."""
    return _round_down(reinvestable(candidates))


def reductions_check(plan: Plan, candidates: dict) -> Check:
    """The reductions add up to what the month allows: every reduce candidate's maximum, or
    the reinvestable limit if that is smaller (each rounded down to R$ 100)."""
    by_id = {c["id"]: c for c in candidates["candidates"]}
    chosen = [by_id[r.candidate_id] for r in plan.reductions if r.candidate_id in by_id]
    most = sum(_round_down(c["max_brl"]) for c in chosen if c["action"] == "reduce")
    expected = min(most, reinvestable_rounded(candidates))
    total = sum(r.amount_brl for r in plan.reductions)
    return Check(
        "the reductions use what the month allows",
        total >= expected - MONEY_TOLERANCE,
        f"reductions {total:,.2f}; the month allows {expected:,.2f} (the candidates' maximum {most:,.2f}, "
        f"reinvestable {reinvestable(candidates):,.2f})",
    )


def expected_budget(candidates: dict) -> float:
    """The month's purchase budget once the reductions use what the month allows (reductions_check)."""
    most = sum(_round_down(c["max_brl"]) for c in candidates["candidates"] if c["action"] == "reduce")
    return purchase_budget(candidates, min(most, reinvestable_rounded(candidates)))


def share_range(candidate: dict, candidates: dict, budget: float) -> tuple[int, int]:
    """(min, max) whole-percent share of the budget for a buy candidate: its BRL range and, while
    its class has another candidate with research as good, the concentration cap."""
    if budget <= 0:
        return 0, 0
    low = math.ceil(100 * candidate["min_brl"] / budget)
    high = math.floor(100 * candidate["max_brl"] / budget)
    rank = RESEARCH_RANK[candidate["research"]]
    if any(
        c["action"] == "buy"
        and c["asset_class"] == candidate["asset_class"]
        and c["id"] != candidate["id"]
        and RESEARCH_RANK[c["research"]] <= rank
        for c in candidates["candidates"]
    ):
        high = min(high, candidates["limits"]["max_product_share_pct"])
    return low, min(high, 100)


def concentration_check(candidates: dict, moves: list[dict]) -> Check:
    """No product takes more than the profile's max_product_share_pct of the budget while its class
    offers another candidate whose research is as good: then the money is split between them."""
    cap = candidates["limits"]["max_product_share_pct"]
    buys = [c for c in candidates["candidates"] if c["action"] == "buy"]
    heavy = []
    for m in moves:
        if m["action"] != "buy" or m["share_pct"] <= cap:
            continue
        rank = RESEARCH_RANK[m["research"]]
        others = [
            c["id"]
            for c in buys
            if c["asset_class"] == m["asset_class"]
            and c["id"] != m["candidate_id"]
            and RESEARCH_RANK[c["research"]] <= rank
        ]
        if others:
            heavy.append(f"{m['candidate_id']} {m['asset']} {m['share_pct']}% (could share with {', '.join(others)})")
    room = MAX_MOVES - len(moves)
    hint = (
        f"; move the excess to one of them: the plan has room for {room} more purchase(s), not more"
        if room > 0
        else "; move the excess to another purchase of the plan in the same class, with no new move"
    )
    return Check(
        f"no product above {cap}% of the budget while its class has another as good",
        not heavy,
        "; ".join(heavy) + hint if heavy else "none",
    )


def limits_after_plan(candidates: dict, moves: list[dict]) -> list[dict]:
    """The profile limits the portfolio still breaks after the plan: what is left, and in how many more letters.

    The monthly limit holds each plan back (the change is gradual), so a cap the
    portfolio breaks by more than one month allows may still be broken after it.
    Only what a move could fix counts: an excess below the minimum ticket is noise
    of the rounding to R$ 100. The letters estimate assumes the next months have
    no idle cash, so each letter may reduce and reinvest up to the monthly limit.
    """
    equity = sum(b["value"] for b in candidates["bands"].values())
    reduced = {m["asset"]: m["amount_brl"] for m in moves if m["action"] == "reduce"}
    monthly = candidates["limits"]["monthly_turnover_max_brl"]
    minimum = candidates["limits"]["min_ticket_brl"]
    groups: dict[str, dict] = {}
    for h in candidates["holdings"]:
        for cap in h["lenses"]["weight"]["caps_exceeded"]:
            key = cap["cap"] if cap["cap"] == "private_credit" else f"{cap['cap']}:{h['asset']}"
            group = groups.setdefault(
                key, {"limit": cap["cap"], "limit_pct": cap["limit_pct"], "assets": [], "excess": cap["excess_brl"]}
            )
            group["assets"].append(h["asset"])
    rows = []
    for g in groups.values():
        excess = g["excess"] - sum(reduced.get(a, 0.0) for a in g["assets"])
        rows.append((g["limit"], g["assets"], g["limit_pct"], excess))
    values = class_values_after(candidates, moves)
    for name in CLASSES:
        high = candidates["bands"][name]["band_pct"][1]
        rows.append(("class_band", [name], high, values[name] - high / 100 * equity))
    return [
        {
            "limit": limit,
            "assets": assets,
            "limit_pct": limit_pct,
            "share_after_pct": round(100 * (limit_pct / 100 * equity + excess) / equity, 2),
            "excess_after_brl": round(excess, 2),
            "more_letters": math.ceil(excess / monthly),
        }
        for limit, assets, limit_pct, excess in rows
        if excess >= minimum
    ]


def without_names(text: str, names: list[str]) -> str:
    """The text with every candidate's name and every B3 ticker taken out, to look for numbers."""
    for name in names:
        text = re.sub(re.escape(name), " ", text, flags=re.IGNORECASE)
    return TICKER.sub(" ", text)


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
        Check(
            f"from 1 to {MAX_MOVES} moves",
            1 <= len(chosen) <= MAX_MOVES,
            f"{len(chosen)} moves: {len(plan.reductions)} reductions, which all stay, and {len(plan.purchases)} "
            f"purchases; at most {max(0, MAX_MOVES - len(asked))} purchases",
        ),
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
                f"{r.amount_brl:,.2f}"
                + (
                    ""
                    if r.amount_brl % ROUND_TO_BRL == 0
                    else f"; the multiple of 100 below is {_round_down(r.amount_brl):,.2f}"
                ),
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

    checks += priority_checks(candidates, moves, budget)
    checks.append(concentration_check(candidates, moves))
    checks.append(middle_check(candidates, moves))
    if plan.reductions:
        checks.append(reductions_check(plan, candidates))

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
    names = sorted({c["asset"] for c in candidates["candidates"]}, key=len, reverse=True)
    with_numbers = [label for label, text in texts if re.search(r"\d", without_names(text, names))]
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
