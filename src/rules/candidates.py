"""Profile rules: metrics.json (+ macro_view.json) -> candidates.json. Code only.

Applies the risk profile (config/profiles/<profile>.yaml) to every holding and to
the buy universe (config/universe.csv), asking four questions of each asset:
  1. suitability: is it allowed for the profile? (R1 stocks, R2 fixed income, funds)
  2. weight: is its class below, inside or above the band? Is a cap exceeded?
  3. research: does the house macro view favor or hurt its segments?
  4. facts: matured, a large drop in the month, data alerts.
The result is a closed list of what may be suggested, each item with a minimum
and maximum in BRL. The LLM later picks from this list: it cannot add an asset
or go past a limit.

Principle: a drop is not a reason to sell. A large monthly drop asks for a
review (R5); a sale is only suggested when the asset is outside the profile and
the scenario is unfavorable, or when a cap or band is exceeded.

The advisor can narrow the list (advisor.yaml, see src/decisions.py): leave a
purchase out, or keep a holding the rules would reduce. Never past the profile:
a reduction that fixes a profile limit stays, and the list always keeps a way
back to the bands (advisor_limits). Candidates keep the ids the advisor saw,
and candidates.json records what was left out and what may not be.
"""

from collections.abc import Callable
from datetime import date
from pathlib import Path

from src import config
from src.decisions import DecisionError, unknown_names
from src.files import read_json, write_json
from src.market import public_data
from src.research.macro_schema import MacroView

CLASSES = ["fixed_income", "multimarket", "equity"]
StockFacts = Callable[[str], dict]  # Yahoo symbol -> first trade and dividend dates (tests pass fixed ones)
BondOffers = Callable[[date], list[dict]]  # day -> Tesouro Direto bonds on sale (tests pass fixed ones)
RATE_INDEX = {"Tesouro IPCA+": "IPCA", "Tesouro Selic": "Selic"}  # what the bond pays on top of its rate


# ---------- small helpers ----------


def _segments(row: dict) -> list[str]:
    """Segments of an asset ("postfixed;private_credit") as a list."""
    return [s for s in row.get("segments", "").split(";") if s]


def _money(value: float) -> float:
    """Money rounded to cents."""
    return round(value, 2)


# ---------- lens 1: suitability ----------


def stock_suitability(
    symbol: str, profile: dict, reference: date, facts_source: StockFacts = public_data.yahoo_stock_facts
) -> dict:
    """R1: consolidated (years listed) and a dividend payer (years with dividends or JCP)."""
    if not symbol:
        return {"result": "unconfirmed", "rule": "R1", "detail": "no market data symbol to check R1"}
    rules = profile["stocks"]
    facts = facts_source(symbol)
    years_listed = (reference - date.fromisoformat(facts["first_trade"])).days / 365.25
    window = list(range(reference.year - rules["dividend_years_window"], reference.year))
    paid = sorted(
        {
            date.fromisoformat(d).year
            for d in facts["dividend_dates"]
            if date.fromisoformat(d) < reference and date.fromisoformat(d).year in window
        }
    )
    consolidated = years_listed >= rules["min_years_listed"]
    pays = len(paid) >= rules["dividend_years_required"]
    return {
        "result": "allowed" if consolidated and pays else "not_allowed",
        "rule": "R1",
        "detail": (
            f"{years_listed:.1f} years listed (minimum {rules['min_years_listed']}); dividends in "
            f"{len(paid)} of {len(window)} years {window[0]}-{window[-1]} "
            f"(minimum {rules['dividend_years_required']})"
        ),
        "years_listed": round(years_listed, 1),
        "dividend_years": paid,
    }


def credit_suitability(grade: str, accepted: list[str], rule: str) -> dict:
    """R2: fixed income and private credit need an accepted credit grade."""
    if not grade:
        return {"result": "unconfirmed", "rule": rule, "detail": "credit quality not on file"}
    ok = grade in accepted
    return {
        "result": "allowed" if ok else "not_allowed",
        "rule": rule,
        "detail": f"credit grade '{grade}' ({'accepted' if ok else 'not accepted'}: {', '.join(accepted)})",
    }


def suitability(row: dict, kind: str, profile: dict, reference: date, facts_source: StockFacts) -> dict:
    """Lens 1: is the asset allowed for the profile? R1 for stocks, R2 for fixed income, the fund rules otherwise."""
    if kind == "stock":
        return stock_suitability(row.get("yahoo_symbol", ""), profile, reference, facts_source)
    grade = row.get("credit_grade", "")
    if kind == "bond" or row["asset_class"] == "fixed_income":
        accepted = profile["fixed_income"]["accepted_credit_grades"]
        if row.get("private_credit") == "yes":
            accepted = profile["funds"]["private_credit_needs_grade"]
        return credit_suitability(grade, accepted, "R2")
    allowed = profile["funds"].get(row["asset_class"]) == "allowed"
    return {
        "result": "allowed" if allowed else "not_allowed",
        "rule": "funds",
        "detail": f"{row['asset_class']} funds are {'allowed' if allowed else 'not allowed'} for this profile",
    }


# ---------- lens 2: weight ----------


def band_status(metrics: dict, profile: dict) -> dict:
    """Each class against its band, in % of total equity, with the BRL gaps."""
    equity = metrics["totals"]["equity"]
    current = {a["asset_class"]: a["value"] for a in metrics["allocation"]}
    bands = {}
    for asset_class, (low, high) in profile["bands"].items():
        value = current.get(asset_class, 0.0)
        pct = 100 * value / equity
        bands[asset_class] = {
            "value": _money(value),
            "share_of_equity_pct": round(pct, 2),
            "band_pct": [low, high],
            "status": "below" if pct < low else "above" if pct > high else "inside",
            "gap_to_floor_brl": _money(max(0.0, low / 100 * equity - value)),
            "room_to_ceiling_brl": _money(max(0.0, high / 100 * equity - value)),
            "excess_brl": _money(max(0.0, value - high / 100 * equity)),
        }
    return bands


def cap_excesses(position: dict, metrics: dict, profile: dict, master_row: dict) -> list[dict]:
    """Lens 2: the profile caps a holding breaks (private credit in total, a single position), with the excess."""
    equity = metrics["totals"]["equity"]
    caps = profile["caps"]
    found = []
    if position["private_credit"]:
        total = metrics["concentration"]["private_credit_value"]
        limit = caps["private_credit_max_pct"] / 100 * equity
        if total > limit:
            found.append(
                {
                    "cap": "private_credit",
                    "limit_pct": caps["private_credit_max_pct"],
                    "current_pct": round(100 * total / equity, 2),
                    "excess_brl": _money(total - limit),
                }
            )
    if master_row.get("credit_grade") != "sovereign":
        limit = caps["single_position_max_pct"] / 100 * equity
        if position["value"] > limit:
            found.append(
                {
                    "cap": "single_position",
                    "limit_pct": caps["single_position_max_pct"],
                    "current_pct": position["share_of_equity_pct"],
                    "excess_brl": _money(position["value"] - limit),
                }
            )
    return found


# ---------- lens 3: research ----------


def active_research_rules(macro: MacroView | None, mapping: dict) -> list[dict]:
    """The rules of config/research_mapping.yaml whose theme and direction the macro view has, with its quote."""
    if macro is None:
        return []
    directions = {t.theme: t for t in macro.themes}
    active = []
    for rule in mapping["rules"]:
        view = directions.get(rule["when"]["theme"])
        if view and view.direction == rule["when"]["direction"]:
            active.append({**rule, "evidence": view.evidence})
    return active


def research_view(segments: list[str], active_rules: list[dict], research_used: bool) -> dict:
    """Lens 3: favorable, unfavorable, mixed or neutral for an asset's segments."""
    if not research_used:
        return {"result": "unknown", "rules": [], "detail": "no macro view available"}
    effects = [
        (rule["id"], segment, rule["effects"][segment])
        for rule in active_rules
        for segment in segments
        if segment in rule["effects"]
    ]
    kinds = {effect for _, _, effect in effects}
    result = "neutral" if not kinds else "mixed" if len(kinds) > 1 else kinds.pop()
    return {
        "result": result,
        "rules": sorted({rule_id for rule_id, _, _ in effects}),
        "detail": [f"{rule_id}: {segment} {effect}" for rule_id, segment, effect in effects],
    }


# ---------- lens 4: facts ----------


def asset_facts(position: dict, metrics: dict, profile: dict) -> list[str]:
    """Lens 4: the data alerts about the asset, plus a large monthly drop (R5)."""
    codes = sorted({a["code"] for a in metrics["alerts"] if position["name"] in a["assets"]})
    drop = position.get("month_return_pct")
    if drop is not None and drop <= -profile["alerts"]["monthly_drop_review_pct"]:
        codes.append("large_monthly_drop")
    return codes


# ---------- decisions ----------


def decide(position: dict, lenses: dict, bands: dict) -> tuple[str, list[str], float]:
    """(decision, reasons, BRL that may be reduced) for a holding, first rule that applies."""
    facts, fit, research = lenses["facts"], lenses["suitability"], lenses["research"]["result"]
    if "matured_bond" in facts:
        return "confirm_matured", ["matured"], 0.0
    if "large_monthly_drop" in facts:  # R5: review, never sell after a drop
        reasons = ["large_monthly_drop"] + ([f"{fit['result']}_{fit['rule']}"] if fit["result"] != "allowed" else [])
        return "review", reasons, 0.0
    if fit["result"] != "allowed":
        reason = f"{fit['result']}_{fit['rule']}"
        if research == "unfavorable":
            return "reduce", [reason, "research_unfavorable"], position["value"]
        return "review", [reason], 0.0
    excess = {c["cap"]: c["excess_brl"] for c in lenses["weight"]["caps_exceeded"]}
    band = bands.get(position["asset_class"])
    if band and band["status"] == "above":
        excess["class_band"] = band["excess_brl"]
    if excess:
        return "reduce", [f"{name}_above_limit" for name in excess], max(excess.values())
    return "hold", [], 0.0


def bond_product(tesouro_type: str, offers: list[dict], reference: date, horizon_years: int) -> dict | None:
    """The bond of one Tesouro type, on sale on the letter's date, that matures closest to the profile's horizon.

    Example: "Tesouro IPCA+" with a 5-year horizon on 07/05/2025 -> Tesouro IPCA+ 2029,
    at IPCA + 7,47% a year. None when no bond of that type was on sale.
    """
    same_type = [o for o in offers if o["type"] == tesouro_type]
    if not same_type:
        return None
    target = date(reference.year + horizon_years, reference.month, min(reference.day, 28))
    best = min(same_type, key=lambda o: abs((date.fromisoformat(o["maturity"]) - target).days))
    return {
        "name": f"{tesouro_type} {best['maturity'][:4]}",
        "maturity": best["maturity"],
        "rate_index": RATE_INDEX.get(tesouro_type),
        "buy_rate_pct": best["buy_rate_pct"],
        "rate_date": reference.isoformat(),
        "source": "Tesouro Transparente: Tesouro Direto buy rates",
    }


def _product_description(product: dict) -> str:
    """The bond's maturity and rate, for the plan's LLM: '; matures 2029-05-15; buy rate on ...: IPCA + 7.47%'."""
    rate = f"{product['buy_rate_pct']}% a year"
    rate = f"{product['rate_index']} + {rate}" if product["rate_index"] else rate
    return f"; matures {product['maturity']}; buy rate on {product['rate_date']}: {rate}"


def _candidate(
    action: str,
    name: str,
    source: str,
    asset_class: str,
    max_brl: float,
    reasons: list[str],
    research: str,
    movement: dict,
    description: str = "",
    product: dict | None = None,
) -> dict | None:
    """One allowed move with its BRL range, or None when the maximum is below the minimum ticket."""
    max_brl = _money(max_brl)
    if max_brl < movement["min_ticket_brl"]:
        return None
    return {
        "action": action,
        "asset": name,
        "source": source,
        "asset_class": asset_class,
        "min_brl": float(movement["min_ticket_brl"]),
        "max_brl": max_brl,
        "reasons": reasons,
        "research": research,
        "description": description,
        "product": product,  # a specific bond with its rate (Tesouro), or None
    }


def build_candidates(
    metrics: dict,
    master: dict,
    universe: list[dict],
    profile: dict,
    mapping: dict,
    macro: MacroView | None,
    reference: date,
    facts_source: StockFacts = public_data.yahoo_stock_facts,
    bond_offers: BondOffers = public_data.tesouro_offers,
) -> dict:
    """Apply the four lenses to every holding and to the buy universe: what candidates.json holds.

    Args:
        metrics: metrics.json of step 2.
        master: the asset master; universe: what may be bought.
        profile: the profile's rules; mapping: the research mapping.
        macro: the month's macro view, or None (the research lens is then skipped).
        reference: the letter's date.
        facts_source: where R1's stock facts come from (tests pass fixed ones).
        bond_offers: the Tesouro Direto bonds on sale on a day (tests pass fixed ones).

    Returns:
        Bands, limits, every holding with its lenses and decision, the candidates
        (each with an id, a minimum and a maximum in BRL) and the items to review.
    """
    equity = metrics["totals"]["equity"]
    movement = profile["movement"]
    monthly_limit = movement["monthly_turnover_max_pct"] / 100 * equity
    bands = band_status(metrics, profile)
    active_rules = active_research_rules(macro, mapping)
    research_used = macro is not None

    holdings, candidates, reviews = [], [], []
    for position in metrics["positions"]:
        row = master.get(position["name"], {"asset_class": position["asset_class"]})
        lenses = {
            "suitability": suitability(row, position["kind"], profile, reference, facts_source),
            "weight": {
                "class_status": bands.get(position["asset_class"], {}).get("status"),
                "caps_exceeded": cap_excesses(position, metrics, profile, row),
            },
            "research": research_view(_segments(row), active_rules, research_used),
            "facts": asset_facts(position, metrics, profile),
        }
        decision, reasons, reducible = decide(position, lenses, bands)
        holdings.append(
            {
                "asset": position["name"],
                "kind": position["kind"],
                "asset_class": position["asset_class"],
                "value": position["value"],
                "share_of_equity_pct": position["share_of_equity_pct"],
                "lenses": lenses,
                "decision": decision,
                "reasons": reasons,
            }
        )
        if decision == "reduce":
            candidate = _candidate(
                "reduce",
                position["name"],
                "holding",
                position["asset_class"],
                min(reducible, position["value"], monthly_limit),
                reasons,
                lenses["research"]["result"],
                movement,
            )
            if candidate:
                candidates.append(candidate)
        elif decision in ("review", "confirm_matured"):
            reviews.append(
                {
                    "action": decision,
                    "asset": position["name"],
                    "value": position["value"],
                    "reasons": reasons,
                    "facts": lenses["facts"],
                }
            )

    # Where new money may go: classes with room under their ceiling, using the
    # universe; an existing holding only when the universe has no product for the class.
    cash_band = profile["bands"]["cash"][1]
    deployable_cash = max(0.0, metrics["totals"]["cash"] - cash_band / 100 * equity)
    universe_rows = []
    offers = bond_offers(reference) if any(item.get("tesouro_type") for item in universe) else []
    for item in universe:
        fit = suitability(item, item["kind"], profile, reference, facts_source)
        research = research_view(_segments(item), active_rules, research_used)
        # A government bond becomes a specific one: maturity and rate on the letter's date.
        product = None
        if item.get("tesouro_type"):
            product = bond_product(item["tesouro_type"], offers, reference, profile["products"]["bond_horizon_years"])
        universe_rows.append(
            {
                "asset": product["name"] if product else item["name"],
                "kind": item["kind"],
                "asset_class": item["asset_class"],
                "suitability": fit,
                "research": research,
                "description": item["description"] + (_product_description(product) if product else ""),
                "product": product,
            }
        )

    for asset_class in CLASSES:
        band = bands[asset_class]
        room = min(band["room_to_ceiling_brl"], monthly_limit)
        reason = "class_below_band" if band["status"] == "below" else "class_has_room"
        options = [
            u
            for u in universe_rows
            if u["asset_class"] == asset_class
            and u["suitability"]["result"] == "allowed"
            and u["research"]["result"] != "unfavorable"
        ]
        for option in options:
            candidate = _candidate(
                "buy",
                option["asset"],
                "universe",
                asset_class,
                room,
                [reason],
                option["research"]["result"],
                movement,
                option["description"],
                option["product"],
            )
            if candidate:
                candidates.append(candidate)
        if not options:
            for h in holdings:
                if (
                    h["asset_class"] == asset_class
                    and h["decision"] == "hold"
                    and h["lenses"]["research"]["result"] != "unfavorable"
                ):
                    candidate = _candidate(
                        "buy",
                        h["asset"],
                        "holding",
                        asset_class,
                        room,
                        [reason, "no_universe_product_for_class"],
                        h["lenses"]["research"]["result"],
                        movement,
                    )
                    if candidate:
                        candidates.append(candidate)

    order = {"favorable": 0, "neutral": 1, "unknown": 1, "mixed": 2, "unfavorable": 3}
    candidates.sort(
        key=lambda c: (
            c["action"] != "reduce",
            "class_below_band" not in c["reasons"],
            order[c["research"]],
            c["asset"],
        )
    )
    for number, candidate in enumerate(candidates, start=1):
        candidate["id"] = f"C{number}"

    return {
        "reference_date": reference.isoformat(),
        "profile": {
            "name": profile["profile"],
            "label": profile["label"],
            "rules_file": config.profile_file(profile["profile"]),
        },
        "research": {
            "used": research_used,
            "active_rules": [{k: r[k] for k in ("id", "when", "effects", "why", "evidence")} for r in active_rules],
            "note": None if research_used else "macro_view.json not found: research lens skipped",
        },
        "limits": {
            "monthly_turnover_max_brl": _money(monthly_limit),
            "monthly_turnover_max_pct": movement["monthly_turnover_max_pct"],
            "min_ticket_brl": float(movement["min_ticket_brl"]),
            "max_product_share_pct": movement["max_product_share_pct"],
            "deployable_cash_brl": _money(deployable_cash),
            "note": "Suggested purchases add up to at most the monthly limit, and must be paid for "
            "with deployable cash plus suggested reductions.",
        },
        "bands": bands,
        "holdings": holdings,
        "universe": universe_rows,
        "candidates": candidates,
        "reviews": reviews,
    }


def _holding_named(name: str, holdings: list[str]) -> str:
    """The one holding a name stands for: its statement name, or the start of it ("Riza Lotus Plus")."""
    found = [h for h in holdings if h.casefold().startswith(name.casefold())]
    if len(found) != 1:
        raise DecisionError(
            f"advisor.yaml: 'keep' has '{name}', which names {len(found)} holdings; use one of {holdings}"
        )
    return found[0]


def required_reduction(candidate: dict) -> bool:
    """A reduction that brings a cap or a band back within the profile ('*_above_limit'): it always stays."""
    return candidate["action"] == "reduce" and any(r.endswith("_above_limit") for r in candidate["reasons"])


def advisor_limits(candidates: list[dict], bands: dict) -> dict:
    """What no advisor decision may take out, so the plan can still bring the portfolio back to the profile.

    The advisor chooses how the portfolio moves back to the profile, never whether:
      - required: reductions that fix a profile limit (a cap or a band). A
        reduction that comes from the scenario (an asset outside the profile
        while the research is unfavorable) is judgment, and the advisor may keep
        the holding this month: without the scenario, the rules themselves would
        only ask for a review.
      - keep_one_of: a class below its band keeps at least one of its
        purchases; and while there is money to invest (idle cash above its
        band, or what the reductions free), at least one purchase stays
        ('cash'): money left idle would take cash past its band.
    """
    buys = [c for c in candidates if c["action"] == "buy"]
    groups = [
        {"class": name, "ids": [c["id"] for c in buys if c["asset_class"] == name]}
        for name in CLASSES
        if bands[name]["status"] == "below"
    ]
    if bands["cash"]["status"] == "above" or any(c["action"] == "reduce" for c in candidates):
        groups.append({"class": "cash", "ids": [c["id"] for c in buys]})
    return {
        "required": [c["id"] for c in candidates if required_reduction(c)],
        "keep_one_of": [g for g in groups if g["ids"]],
    }


def limit_breaches(result: dict, remove: tuple[str, ...], kept: list[str]) -> list[str]:
    """What in the advisor's decisions would take the portfolio past its profile (empty if nothing)."""
    limits = advisor_limits(result["candidates"], result["bands"])
    by_id = {c["id"]: c for c in result["candidates"]}
    breaches = [
        f"'remove' has {i}, a reduction of {by_id[i]['asset']}: to not reduce a holding, use 'keep'"
        for i in remove
        if by_id[i]["action"] == "reduce"
    ]
    breaches += [
        f"'keep' has {c['asset']}, but its reduction ({c['id']}) fixes a profile limit "
        f"({', '.join(c['reasons'])}), so it stays"
        for c in result["candidates"]
        if c["asset"] in kept and c["id"] in limits["required"]
    ]
    breaches += [
        (
            f"'remove' takes out every purchase, but there is money to invest (idle cash above its band, "
            f"or what the reductions free): keep at least one of {g['ids']}"
            if g["class"] == "cash"
            else f"'remove' takes out every purchase of {g['class']}, which is below its band: "
            f"keep at least one of {g['ids']}"
        )
        for g in limits["keep_one_of"]
        if set(g["ids"]) <= set(remove)
    ]
    return breaches


def apply_advisor(result: dict, remove: tuple[str, ...] = (), keep: tuple[str, ...] = ()) -> dict:
    """Leave out what the advisor decided: the purchases they removed, the reductions of holdings they keep.

    Ids were given before, so the other candidates keep the ids the advisor saw.
    A kept holding is no longer reduced, so the month's purchase budget shrinks.
    candidates.json records the decisions and the limits that hold for the list
    left (for the advisor sheet).

    Raises:
        DecisionError: an id is not a candidate, a name is not exactly one
            holding, or a decision goes past the profile (advisor_limits).
    """
    unknown_names(remove, [c["id"] for c in result["candidates"]], "remove")
    kept = [_holding_named(name, [h["asset"] for h in result["holdings"]]) for name in keep]
    breaches = limit_breaches(result, remove, kept)
    if breaches:
        raise DecisionError("advisor.yaml goes past the client's profile:\n  - " + "\n  - ".join(breaches))
    left_out = [
        c for c in result["candidates"] if c["id"] in remove or (c["action"] == "reduce" and c["asset"] in kept)
    ]
    reductions = {c["asset"]: c["id"] for c in left_out if c["action"] == "reduce"}
    candidates = [c for c in result["candidates"] if c not in left_out]
    return {
        **result,
        "candidates": candidates,
        "advisor": {
            "removed": [{k: c[k] for k in ("id", "action", "asset")} for c in left_out if c["id"] in remove],
            "kept": [{"asset": asset, "reduction_left_out": reductions.get(asset)} for asset in kept],
            "limits": advisor_limits(candidates, result["bands"]),
        },
    }


def build_candidates_file(
    metrics_file: Path,
    client_dir: Path,
    out_dir: Path,
    reference: date,
    macro_file: Path,
    remove: tuple[str, ...] = (),
    keep: tuple[str, ...] = (),
) -> Path:
    """Read metrics.json, the client's profile and the configuration; write out_dir/candidates.json.

    Args:
        metrics_file: metrics.json of step 2.
        client_dir: the client's folder (its risk_profile.txt names the profile).
        out_dir: the client's output folder for the month.
        reference: the letter's date.
        macro_file: the month's macro view, shared by every client (it may not exist).
        remove: candidate ids the advisor left out (advisor.yaml).
        keep: holdings the advisor does not want reduced this month (advisor.yaml).
    """
    profile = config.load_profile(
        config.client_profile_name((client_dir / "risk_profile.txt").read_text(encoding="utf-8"))
    )
    macro = MacroView.model_validate_json(macro_file.read_text(encoding="utf-8")) if macro_file.exists() else None
    result = build_candidates(
        read_json(metrics_file),
        config.load_asset_master(),
        config.load_universe(),
        profile,
        config.load_research_mapping(),
        macro,
        reference,
    )
    out = out_dir / "candidates.json"
    result = apply_advisor(result, remove, keep)
    write_json(out, result)
    return out
