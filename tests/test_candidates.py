"""Profile rules without network: stock facts and market data are fixed."""

import copy
import csv
import json
from datetime import date
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from src.config import client_profile_name, load_asset_master, load_profile
from src.metrics.month import compute_metrics
from src.research.macro_schema import MacroView
from src.rules.candidates import bond_product, build_candidates, stock_suitability
from tests.test_month import FALL_MONTH, MASTER, REFERENCE, STATEMENT, fake_market

ROOT = Path(__file__).resolve().parents[1]
PROFILE = load_profile("moderado")
MAPPING = yaml.safe_load((ROOT / "config/research_mapping.yaml").read_text(encoding="utf-8"))
MACRO = MacroView.model_validate_json((ROOT / "tests/fixtures/macro_view_2025-02-06.json").read_text(encoding="utf-8"))
with (ROOT / "config/universe.csv").open(encoding="utf-8", newline="") as f:
    UNIVERSE = list(csv.DictReader(f))
FULL_MASTER = {name: row for name, row in load_asset_master().items()}


def facts(first_trade: str, years: list[int]) -> dict:
    return {"first_trade": first_trade, "dividend_dates": [f"{y}-06-15" for y in years]}


# What Yahoo Finance showed on 14/12/2026, reduced to what R1 needs.
STOCK_FACTS = {
    "LREN3.SA": facts("2000-01-04", [2020, 2021, 2022, 2023, 2024]),
    "MBRF3.SA": facts("2007-06-29", [2021, 2022, 2024]),
    "AZZA3.SA": facts("2011-02-02", [2020, 2021, 2022, 2023, 2024]),
    "HAPV3.SA": facts("2018-04-26", [2020, 2021]),
}


def fake_facts(symbol: str) -> dict:
    return STOCK_FACTS.get(symbol, facts("2000-01-03", [2020, 2021, 2022, 2023, 2024]))


# Part of what Tesouro Transparente showed on sale on 07/05/2025.
BOND_OFFERS = [
    {"type": "Tesouro IPCA+", "maturity": "2029-05-15", "buy_rate_pct": 7.47},
    {"type": "Tesouro IPCA+", "maturity": "2035-05-15", "buy_rate_pct": 7.34},
    {"type": "Tesouro Selic", "maturity": "2029-03-01", "buy_rate_pct": 0.11},
    {"type": "Tesouro Selic", "maturity": "2031-03-01", "buy_rate_pct": 0.12},
]


def fake_offers(day: date) -> list[dict]:
    return BOND_OFFERS


def run(macro=None, metrics=None):
    metrics = metrics or compute_metrics(STATEMENT, MASTER, fake_market(closes=FALL_MONTH), REFERENCE)
    return build_candidates(metrics, FULL_MASTER, UNIVERSE, PROFILE, MAPPING, macro, REFERENCE, fake_facts, fake_offers)


def test_a_government_bond_is_the_one_closest_to_the_profile_horizon():
    bond = bond_product("Tesouro IPCA+", BOND_OFFERS, REFERENCE, 5)
    assert bond["name"] == "Tesouro IPCA+ 2029"  # 4 years from 2025; 2035 is 10
    assert (bond["rate_index"], bond["buy_rate_pct"], bond["rate_date"]) == ("IPCA", 7.47, "2025-05-07")
    assert bond_product("Tesouro Prefixado", BOND_OFFERS, REFERENCE, 5) is None


def test_the_plan_sees_the_bond_maturity_and_rate():
    ipca = next(c for c in run(MACRO)["candidates"] if c["asset"].startswith("Tesouro IPCA+"))
    assert ipca["asset"] == "Tesouro IPCA+ 2029" and ipca["product"]["buy_rate_pct"] == 7.47
    assert ipca["description"].endswith("buy rate on 2025-05-07: IPCA + 7.47% a year")


def holding(result, name):
    return next(h for h in result["holdings"] if h["asset"] == name)


def test_profile_is_read_from_the_profile_text():
    text = (ROOT / "data/clients/albert/risk_profile.txt").read_text(encoding="utf-8")
    assert client_profile_name(text) == "moderado"


def test_r1_needs_ten_years_listed_and_dividends_in_four_of_five_years():
    assert stock_suitability("LREN3.SA", PROFILE, REFERENCE, fake_facts)["result"] == "allowed"
    mrfg = stock_suitability("MBRF3.SA", PROFILE, REFERENCE, fake_facts)
    assert mrfg["result"] == "not_allowed" and mrfg["dividend_years"] == [2021, 2022, 2024]
    hapv = stock_suitability("HAPV3.SA", PROFILE, REFERENCE, fake_facts)
    assert hapv["result"] == "not_allowed" and hapv["years_listed"] < 10


def test_r1_ignores_dividends_after_the_reference_date():
    # 2025 is after the letter date (07/05/2025), so it must not count.
    late = lambda _: facts("2000-01-03", [2021, 2022, 2023, 2025])  # noqa: E731
    assert stock_suitability("X.SA", PROFILE, date(2025, 5, 7), late)["result"] == "not_allowed"


def test_albert_meets_the_agreed_outcomes():
    result = run()
    # 1. Cash above the 5% band can go to government bonds.
    assert result["limits"]["deployable_cash_brl"] == pytest.approx(55329.68)
    selic = next(c for c in result["candidates"] if c["asset"] == "Tesouro Selic 2031")
    assert selic["action"] == "buy" and selic["max_brl"] >= result["limits"]["deployable_cash_brl"]
    # 2. The matured CDB must be confirmed.
    reviews = {r["asset"]: r for r in result["reviews"]}
    assert reviews["CDB BANCO C6 CONSIGNADO S.A. - SET/2024"]["action"] == "confirm_matured"
    # 3. MRFG3 dropped 16.4%: review, never a sale.
    assert reviews["MRFG3"]["reasons"] == ["large_monthly_drop", "not_allowed_R1"]
    assert not any(c["asset"] == "MRFG3" for c in result["candidates"])
    # 4. HAPV3 was tested against the dividend rule and failed.
    assert holding(result, "HAPV3")["lenses"]["suitability"]["result"] == "not_allowed"


def test_bands_and_caps():
    result = run()
    status = {name: band["status"] for name, band in result["bands"].items()}
    assert status == {"fixed_income": "below", "multimarket": "below", "equity": "inside", "cash": "above"}
    riza = holding(result, "Riza Lotus Plus Advisory FIC FIRF REF DI CP")
    assert {c["cap"] for c in riza["lenses"]["weight"]["caps_exceeded"]} == {"private_credit", "single_position"}
    assert riza["decision"] == "reduce"


def test_every_amount_respects_the_limits():
    result = run(MACRO)
    limits = result["limits"]
    for candidate in result["candidates"]:
        assert limits["min_ticket_brl"] <= candidate["max_brl"] <= limits["monthly_turnover_max_brl"]
    assert [c["id"] for c in result["candidates"]] == [f"C{n}" for n in range(1, len(result["candidates"]) + 1)]


def test_universe_first_existing_holding_only_when_the_class_has_no_product():
    buys = {c["asset"]: c for c in run()["candidates"] if c["action"] == "buy"}
    assert buys["Ibiuna Hedge ST Advisory FIC FIM"]["reasons"] == ["class_below_band", "no_universe_product_for_class"]
    assert "Trend Investback FIC FIRF Simples" not in buys  # fixed income has universe products


def test_research_lens_uses_the_mapping():
    result = run(MACRO)
    assert {r["id"] for r in result["research"]["active_rules"]} == {"M1", "M2", "M3", "M4", "M5"}
    # Unconfirmed credit quality and an unfavorable scenario: reduce gradually.
    assert holding(result, "Brave I FIC FIM CP")["decision"] == "reduce"
    # An unfavorable scenario alone is not a reason to sell an allowed stock.
    lren = holding(result, "LREN3")
    assert lren["lenses"]["research"]["result"] == "unfavorable" and lren["decision"] == "hold"
    # Unfavorable research removes buy options.
    assert {
        c["asset"] for c in result["candidates"] if c["research"] == "unfavorable" and c["action"] == "buy"
    } == set()


def test_a_large_drop_never_triggers_a_sale():
    metrics = compute_metrics(STATEMENT, MASTER, fake_market(closes=FALL_MONTH), REFERENCE)
    metrics = copy.deepcopy(metrics)
    riza = next(p for p in metrics["positions"] if p["name"].startswith("Riza"))
    riza["month_return_pct"] = -20.0  # caps are exceeded, but the drop wins: review only
    result = run(metrics=metrics)
    assert holding(result, riza["name"])["decision"] == "review"
    assert not any(c["asset"] == riza["name"] for c in result["candidates"])


def test_macro_schema_rejects_a_direction_from_another_theme():
    data = json.loads((ROOT / "tests/fixtures/macro_view_2025-02-06.json").read_text(encoding="utf-8"))
    data["themes"][0]["direction"] = "slowing"  # selic cannot be "slowing"
    with pytest.raises(ValidationError):
        MacroView.model_validate(data)
