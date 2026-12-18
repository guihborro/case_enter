"""Step 2 without network: the public data is replaced by fixed values."""

import json
from datetime import date, timedelta
from pathlib import Path

import pytest

from src import format_br as br
from src.config import load_asset_master
from src.ingest.statement_schema import Statement
from src.metrics.market_data import MarketData, load_price_file, quota_months
from src.metrics.month import cdi_return, compute_metrics, latest_published_ipca
from src.metrics.window import Window, month_window

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = date(2025, 5, 7)
STATEMENT = Statement.model_validate(
    json.loads((ROOT / "tests/fixtures/albert_statement.json").read_text(encoding="utf-8"))
)
MASTER = load_asset_master()
PRICE_FILE = load_price_file(ROOT / "data/market/stock_prices_2025-05-07.csv")
# B3 closes on 07/04/2025 and 07/05/2025 (Yahoo Finance, checked by hand on 17/12/2026). HAPV3 is
# adjusted for its 15:1 reverse split of June 2025 (2,06 -> 2,25 on the day): the month is the same.
B3_CLOSES = {"LREN3": (12.12, 14.37), "MRFG3": (18.55, 20.57), "ARZZ3": (24.22, 31.50), "HAPV3": (30.90, 33.75)}
# The same month, but MRFG3 falls 16.4% (the case file's move): the rules for a fall need one to test.
FALL_MONTH = {**B3_CLOSES, "MRFG3": (12.27, 10.26)}


def business_days(start: date, end: date) -> list[date]:
    days, day = [], start
    while day <= end:
        if day.weekday() < 5:
            days.append(day)
        day += timedelta(days=1)
    return days


BRAVE_CNPJ = "35.726.300/0001-37"  # a FIDC since 11/2024: no daily quota at the CVM, as in the real data
# Brave 90's CVM monthly report for May 2025, as published (tables X_2 and X_3).
BRAVE_MAY_2025 = {
    "date": "2025-05-31",
    "subclasses": [
        {"name": "Subclasse Senior Série 1", "quotas": 608679357.03, "return_pct": 1.29},
        {"name": "Subclasse Subordinada Subordinada 1 |", "quotas": 0.0, "return_pct": 0.0},
    ],
}


def fake_market(fund_growth: float = 1.01, closes: dict = B3_CLOSES, price_file: dict = PRICE_FILE) -> MarketData:
    days = business_days(date(2025, 3, 28), REFERENCE)
    cnpjs = {row["cnpj"] for row in MASTER.values() if row["cnpj"]} - {BRAVE_CNPJ}
    return MarketData(
        stock_closes={ticker: {date(2025, 4, 7): start, REFERENCE: end} for ticker, (start, end) in closes.items()},
        fund_quotas={cnpj: {date(2025, 4, 7): 100.0, REFERENCE: 100.0 * fund_growth} for cnpj in cnpjs},
        cdi_daily=[(d, 0.05) for d in days if d >= date(2025, 4, 7)],
        ibovespa={date(2025, 4, 7): 100.0, REFERENCE: 106.0},
        ipca_month=[(date(2025, 3, 1), 0.56), (date(2025, 4, 1), 0.43)],
        ipca_12m=[(date(2025, 3, 1), 5.48), (date(2025, 4, 1), 5.53)],
        price_file=price_file,
    )


@pytest.fixture
def metrics():
    return compute_metrics(STATEMENT, MASTER, fake_market(), REFERENCE)


def test_month_window_goes_back_one_month():
    assert month_window(date(2025, 5, 7)) == Window(date(2025, 4, 7), date(2025, 5, 7))
    assert month_window(date(2025, 3, 31)).start == date(2025, 2, 28)
    assert month_window(date(2025, 1, 15)).start == date(2024, 12, 15)


def test_quota_files_cover_a_holiday_right_after_the_month_turn():
    # 1 May is a holiday: the start quota is from 30 April, in April's file.
    assert quota_months(Window(date(2025, 5, 1), date(2025, 6, 1))) == {"202504", "202505", "202506"}
    assert quota_months(Window(date(2025, 4, 7), date(2025, 5, 7))) == {"202504", "202505"}


def test_ipca_uses_only_what_was_published_on_the_reference_date():
    months = [(date(2025, 3, 1), 0.56), (date(2025, 4, 1), 0.43)]
    twelve = [(date(2025, 3, 1), 5.48), (date(2025, 4, 1), 5.53)]
    # April's IPCA came out on 9 May: a letter dated 7 May must still use March.
    assert latest_published_ipca(months, twelve, date(2025, 5, 7))["month"] == "2025-03"
    assert latest_published_ipca(months, twelve, date(2025, 5, 20))["month"] == "2025-04"


def test_cdi_compounds_from_start_and_excludes_the_end_day():
    rates = [(date(2025, 4, 7), 1.0), (date(2025, 4, 8), 1.0), (date(2025, 4, 9), 1.0)]
    result = cdi_return(rates, Window(date(2025, 4, 7), date(2025, 4, 9)))
    assert result["business_days"] == 2
    assert result["return_pct"] == pytest.approx(2.01)


def test_stock_month_comes_from_the_b3_closes(metrics):
    # Like a fund: the month return of the closes, applied to the value in the statement.
    hapv = next(p for p in metrics["positions"] if p["name"] == "HAPV3")
    assert hapv["month_return_pct"] == pytest.approx(9.2233, abs=1e-4)  # 2,06 -> 2,25, not the file's +76.44%
    assert hapv["value"] == 6143.14
    assert hapv["month_pnl"] == pytest.approx(6143.14 - 6143.14 / (33.75 / 30.90), abs=0.01)
    stocks = metrics["month"]["stocks"]
    assert stocks["return_pct"] == pytest.approx(17.3422, abs=1e-4)
    assert stocks["value"] == pytest.approx(60311.79)


def test_the_case_price_file_is_only_compared(metrics):
    gaps = next(a for a in metrics["alerts"] if a["code"] == "price_file_differs")
    assert gaps["severity"] == "review" and gaps["assets"] == ["LREN3", "MRFG3", "ARZZ3", "HAPV3"]
    assert "HAPV3 +76,4% no arquivo (de R$ 2,25 para R$ 3,97), +9,2% na B3" in gaps["message"]
    same = compute_metrics(STATEMENT, MASTER, fake_market(price_file={}), REFERENCE)
    assert same["month"] == metrics["month"]
    assert "price_file_differs" not in {a["code"] for a in same["alerts"]}


def test_a_stock_without_closes_has_no_month_and_an_alert():
    closes = {t: c for t, c in B3_CLOSES.items() if t != "HAPV3"}
    metrics = compute_metrics(STATEMENT, MASTER, fake_market(closes=closes), REFERENCE)
    hapv = next(p for p in metrics["positions"] if p["name"] == "HAPV3")
    assert "month_pnl" not in hapv and hapv["return_note"] == "B3 close missing"
    assert next(a for a in metrics["alerts"] if a["code"] == "stock_close_missing")["assets"] == ["HAPV3"]


def test_fund_month_comes_from_the_quotas(metrics):
    riza = next(p for p in metrics["positions"] if p["name"].startswith("Riza"))
    assert riza["month_return_pct"] == pytest.approx(1.0)
    assert riza["month_pnl"] == pytest.approx(96178.73 - 96178.73 / 1.01, abs=0.01)


def test_allocation_adds_up_to_total_equity(metrics):
    assert sum(a["value"] for a in metrics["allocation"]) == pytest.approx(STATEMENT.total_equity, abs=0.01)
    assert sum(a["share_of_equity_pct"] for a in metrics["allocation"]) == pytest.approx(100, abs=0.01)
    shares = {a["asset_class"]: round(a["share_of_equity_pct"], 1) for a in metrics["allocation"]}
    # Brave I (private credit) counts as fixed income and credit; see config/README.md.
    assert shares == {"fixed_income": 54.2, "multimarket": 3.0, "equity": 23.5, "cash": 19.3}
    assert round(metrics["concentration"]["private_credit_share_of_equity_pct"], 1) == 43.6


def test_idle_cash_cost_uses_the_cdi_of_the_window(metrics):
    cdi = metrics["benchmarks"]["cdi"]["return_pct"]
    assert metrics["cash"]["cdi_income_missed"] == pytest.approx(74672.62 * cdi / 100, abs=0.01)


def test_data_problems_become_alerts_not_fixes(metrics):
    codes = sorted(a["code"] for a in metrics["alerts"])
    assert codes == [
        "fund_quota_missing",
        "large_monthly_move",  # ARZZ3 +30.1% at the B3
        "matured_bond",
        "price_file_differs",
        "stale_statement_quote",
        "ticker_changed",
    ]
    without = {p["name"] for p in metrics["month"]["all_with_data"]["without_return"]}
    assert without == {"Brave I FIC FIM CP", "CDB BANCO C6 CONSIGNADO S.A. - SET/2024"}


def test_a_fund_without_daily_quota_tells_the_advisor_why(metrics):
    brave = next(a for a in metrics["alerts"] if a["code"] == "fund_quota_missing")
    assert brave["assets"] == ["Brave I FIC FIM CP"] and "FIDC" in brave["message"]


def test_contributions_split_the_month_gain(metrics):
    shares = [p["contribution_pct"] for p in metrics["positions"] if "contribution_pct" in p]
    assert len(shares) == metrics["month"]["all_with_data"]["assets"]
    assert sum(shares) == pytest.approx(100, abs=0.01)
    hapv3 = next(p for p in metrics["positions"] if p["name"] == "HAPV3")
    assert hapv3["contribution_pct"] == pytest.approx(
        100 * hapv3["month_pnl"] / metrics["month"]["all_with_data"]["pnl"], abs=0.001
    )


def test_in_a_month_with_a_loss_only_the_losers_get_a_share_of_the_loss():
    falling = {name: (end, start) for name, (start, end) in B3_CLOSES.items()}  # every stock falls
    metrics = compute_metrics(STATEMENT, MASTER, fake_market(fund_growth=0.97, closes=falling), REFERENCE)
    total = metrics["month"]["all_with_data"]["pnl"]
    assert total < 0
    shared = [p for p in metrics["positions"] if "contribution_pct" in p]
    assert shared and all(p["month_pnl"] < 0 and p["contribution_pct"] > 0 for p in shared)
    assert sum(p["contribution_pct"] for p in shared) == pytest.approx(100, abs=0.01)


def test_a_fidc_month_comes_from_its_monthly_report_in_place_of_the_window():
    # Decision of 18/12/2026: 30/04 stands in for 07/04 and 31/05 for 07/05 (the May report).
    market = fake_market()
    market.fidc_reports = {BRAVE_CNPJ: BRAVE_MAY_2025}
    metrics = compute_metrics(STATEMENT, MASTER, market, REFERENCE)
    brave = next(p for p in metrics["positions"] if p["name"] == "Brave I FIC FIM CP")
    assert brave["month_return_pct"] == 1.29  # the reported return, not the rounded quotas
    assert brave["month_pnl"] == pytest.approx(brave["value"] - brave["value"] / 1.0129, abs=0.01)
    assert brave["fidc_report"]["start"] == "2025-04-30" and brave["fidc_report"]["end"] == "2025-05-31"
    assert brave["fidc_report"]["stands_in_for"] == {"start": "2025-04-07", "end": "2025-05-07"}
    alert = next(a for a in metrics["alerts"] if a["code"] == "fund_monthly_report")
    assert "30/04/2025 a 31/05/2025" in alert["message"] and "07/04/2025 a 07/05/2025" in alert["message"]
    assert "fund_quota_missing" not in {a["code"] for a in metrics["alerts"]}
    without = {p["name"] for p in metrics["month"]["all_with_data"]["without_return"]}
    assert without == {"CDB BANCO C6 CONSIGNADO S.A. - SET/2024"}


def test_a_fidc_with_no_report_yet_or_two_subclasses_held_has_no_month():
    # On the letter's real date (07/05/2025) the May report did not exist yet: the CVM answers 404.
    market = fake_market()
    no_report = compute_metrics(STATEMENT, MASTER, market, REFERENCE)
    market.fidc_reports = {
        BRAVE_CNPJ: {"date": "2025-05-31", "subclasses": [dict(s, quotas=1.0) for s in BRAVE_MAY_2025["subclasses"]]}
    }
    two_held = compute_metrics(STATEMENT, MASTER, market, REFERENCE)
    for metrics, why in ((no_report, "sem informe mensal"), (two_held, "mais de uma subclasse")):
        brave = next(p for p in metrics["positions"] if p["name"] == "Brave I FIC FIM CP")
        alert = next(a for a in metrics["alerts"] if a["code"] == "fund_quota_missing")
        assert brave.get("month_pnl") is None and why in alert["message"]


def test_missing_quota_is_an_alert():
    market = fake_market()
    market.fund_quotas = {cnpj: {} for cnpj in market.fund_quotas}
    metrics = compute_metrics(STATEMENT, MASTER, market, REFERENCE)
    assert sum(a["code"] == "fund_quota_missing" for a in metrics["alerts"]) == 7


def test_brazilian_formats():
    assert br.brl(1925.97) == "R$ 1.925,97"
    assert br.brl(-3023.04) == "-R$ 3.023,04"
    assert br.pct(3.2989, signed=True) == "+3,30%"
    assert br.day(date(2025, 5, 7)) == "07/05/2025"
