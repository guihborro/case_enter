"""The market data one month needs, gathered in one object so the calculation needs no network.

Stock closes, fund quotas, CDI, Ibovespa and IPCA come from public sources
(src/market/public_data.py, cached in data/external/). The case price file is read
too, but only to compare: it is unfinished (docs/pipeline.md, step 2).
Tests build a MarketData by hand with fixed values.
"""

from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

from src.files import read_csv
from src.market import public_data
from src.metrics.window import Window

MAX_QUOTE_GAP_DAYS = 5  # a fund quota or close older than this, at a window edge, is treated as missing


@dataclass
class MarketData:
    """Prices, quotas and rates for one window."""

    stock_closes: dict[str, dict[date, float]]  # statement ticker -> {date: B3 daily close}
    fund_quotas: dict[str, dict[date, float]]  # CNPJ -> {date: quota}
    cdi_daily: list[tuple[date, float]]  # (date, CDI rate in % per day)
    ibovespa: dict[date, float]  # date -> close
    ipca_month: list[tuple[date, float]]  # (first day of month, IPCA of the month in %)
    ipca_12m: list[tuple[date, float]]  # (first day of month, IPCA over 12 months in %)
    price_file: dict[str, tuple[float, float]] = field(default_factory=dict)  # case file, to compare only
    fidc_reports: dict[str, dict] = field(default_factory=dict)  # CNPJ -> FIDC monthly report (fidc_report_month)


def load_price_file(path: Path) -> dict[str, tuple[float, float]]:
    """The case price file: ticker -> (current price, last month price), stocks only."""
    return {
        row["Asset"]: (float(row["Current price"]), float(row["Last month price"]))
        for row in read_csv(path, encoding="utf-8-sig")
        if row["Asset class"] == "Stocks"
    }


def quota_months(window: Window) -> set[str]:
    """CVM monthly files (YYYYMM) needed for the quotas at both window edges.

    A window edge on a holiday right after a month turn needs the previous month's file.
    """
    return {
        f"{day - timedelta(days=back):%Y%m}" for day in (window.start, window.end) for back in (0, MAX_QUOTE_GAP_DAYS)
    }


def fidc_report_month(window: Window) -> str:
    """The month (YYYYMM) whose FIDC monthly report stands in for the window.

    A FIDC has no daily quota, so the window's two days have no value. Decision of
    Guilherme (18/12/2026): each day moves to the end of its own month, so 30/04
    stands in for 07/04 and 31/05 for 07/05, and the fund's month is the one it
    reported for the month the window ends in (May, for the letter of 07/05/2025).
    """
    return f"{window.end:%Y%m}"


def load_market_data(window: Window, master: dict[str, dict], price_file: Path | None) -> MarketData:
    """Everything the month's calculation needs, from the public sources.

    Args:
        window: the month analyzed.
        master: the asset master (the funds' CNPJs, the stocks' Yahoo symbols).
        price_file: the case price file for the reference date, if there is one (only compared).
    """
    cnpjs = {row["cnpj"] for row in master.values() if row["cnpj"]}
    fidcs = {row["cnpj"] for row in master.values() if row["cnpj"] and row.get("cvm_report") == "fidc_monthly"}
    stocks = [name for name, row in master.items() if row["kind"] == "stock" and row["yahoo_symbol"]]
    symbols = {name: master[name]["yahoo_symbol"] for name in stocks}
    lookback = window.start - timedelta(days=10)  # room for holidays at the window edges
    ipca_from = date(window.end.year - 1, window.end.month, 1)
    return MarketData(
        # Yahoo adjusts past closes for later splits (HAPV3 grouped 15:1 in June 2025): the month return is the same.
        stock_closes={name: public_data.yahoo_closes(symbol, lookback, window.end) for name, symbol in symbols.items()},
        fund_quotas=public_data.cvm_quotas(cnpjs, quota_months(window)),
        cdi_daily=public_data.bcb_series(public_data.SGS_CDI_DAILY, window.start, window.end),
        ibovespa=public_data.yahoo_closes("^BVSP", lookback, window.end),
        ipca_month=public_data.bcb_series(public_data.SGS_IPCA_MONTH, ipca_from, window.end),
        ipca_12m=public_data.bcb_series(public_data.SGS_IPCA_12M, ipca_from, window.end),
        price_file=load_price_file(price_file) if price_file else {},
        fidc_reports=public_data.cvm_fidc_month(fidcs, fidc_report_month(window)) if fidcs else {},
    )
