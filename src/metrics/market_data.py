"""The market data one month needs, gathered in one object so the calculation needs no network.

Stock prices come from the case price file; fund quotas, CDI, Ibovespa and IPCA
from public sources (src/market/public_data.py, cached in data/external/).
Tests build a MarketData by hand with fixed values.
"""

from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

from src.files import read_csv
from src.market import public_data
from src.metrics.window import Window

MAX_QUOTE_GAP_DAYS = 5  # a fund quota or close older than this, at a window edge, is treated as missing


@dataclass
class MarketData:
    """Prices, quotas and rates for one window."""

    stock_prices: dict[str, tuple[float, float]]  # ticker -> (current price, last month price)
    fund_quotas: dict[str, dict[date, float]]  # CNPJ -> {date: quota}
    cdi_daily: list[tuple[date, float]]  # (date, CDI rate in % per day)
    ibovespa: dict[date, float]  # date -> close
    ipca_month: list[tuple[date, float]]  # (first day of month, IPCA of the month in %)
    ipca_12m: list[tuple[date, float]]  # (first day of month, IPCA over 12 months in %)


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


def load_market_data(window: Window, master: dict[str, dict], price_file: Path) -> MarketData:
    """Everything the month's calculation needs, from the price file and the public sources.

    Args:
        window: the month analyzed.
        master: the asset master (for the funds' CNPJs).
        price_file: the case price file for the reference date.
    """
    cnpjs = {row["cnpj"] for row in master.values() if row["cnpj"]}
    lookback = window.start - timedelta(days=10)  # room for holidays at the window edges
    ipca_from = date(window.end.year - 1, window.end.month, 1)
    return MarketData(
        stock_prices=load_price_file(price_file),
        fund_quotas=public_data.cvm_quotas(cnpjs, quota_months(window)),
        cdi_daily=public_data.bcb_series(public_data.SGS_CDI_DAILY, window.start, window.end),
        ibovespa=public_data.yahoo_closes("^BVSP", lookback, window.end),
        ipca_month=public_data.bcb_series(public_data.SGS_IPCA_MONTH, ipca_from, window.end),
        ipca_12m=public_data.bcb_series(public_data.SGS_IPCA_12M, ipca_from, window.end),
    )
