"""Step 2: portfolio.json -> metrics.json. Everything here is code, no LLM.

What the month looked like, for the letter's first part ("how the portfolio did"):
  - month return of each asset, of stocks, of funds and of all assets with data;
  - benchmarks for the same window: CDI, Ibovespa; and the latest published IPCA;
  - allocation by asset class, concentration, idle cash and what it missed;
  - data alerts for the advisor: anything odd is flagged, never silently fixed.

Sources of the month return, applied to the value in the statement:
  - stocks: the B3 daily close (via Yahoo Finance) on the first and last day of the window;
  - funds: the daily quota published by the CVM, on the same two days
    (the statement has no monthly figure for funds); a FIDC, which publishes no
    daily quota, by the return in its monthly report (see _fidc);
  - bonds: no public daily price, so no monthly return.
The case price file is only compared: the case calls it unfinished, and none of
its rows matches the window (HAPV3 even mixes two years). The advisor sees the gap.

Units: money in BRL; every *_pct field in percentage points (3.30 means 3.30%).
"""

from datetime import date, timedelta
from pathlib import Path

from src import format_br as br
from src.config import load_asset_master
from src.files import read_json, write_json
from src.ingest.statement_schema import FixedIncome, Fund, Statement, Stock, asset_name
from src.metrics.market_data import MAX_QUOTE_GAP_DAYS, MarketData, load_market_data
from src.metrics.window import Window, month_window

LARGE_MOVE_PCT = 30.0  # a stock moving this much in a month is checked before the letter goes out
PRICE_FILE_GAP_PP = 1.0  # case price file vs B3 close: a larger gap in the month return is shown to the advisor
IPCA_PUBLIC_FROM_DAY = 15  # IPCA of month M is treated as public from this day of month M+1
KIND = {"stocks": "stock", "funds": "fund", "fixed_income": "bond"}


# ---------- small helpers ----------


def _pp(ratio: float) -> float:
    """Ratio to percentage points, rounded: 0.033 -> 3.3."""
    return round(100 * ratio, 4)


def _money(value: float) -> float:
    """Money rounded to cents."""
    return round(value, 2)


def _on_or_before(series: dict[date, float], day: date) -> tuple[date, float] | None:
    """(date, value) on the day, or on the closest earlier day within MAX_QUOTE_GAP_DAYS (holidays)."""
    for back in range(MAX_QUOTE_GAP_DAYS + 1):
        candidate = day - timedelta(days=back)
        if candidate in series:
            return candidate, series[candidate]
    return None


def _alert(code: str, severity: str, assets: list[str], message: str) -> dict:
    """severity: 'review' must be checked before the letter is sent; 'info' is context."""
    return {"code": code, "severity": severity, "assets": assets, "message": message}


def with_ids(alerts: list[dict]) -> list[dict]:
    """Give each alert the id the advisor confirms it by (advisor.yaml): its code, or code:asset if the code repeats."""
    codes = [a["code"] for a in alerts]
    return [{"id": a["code"] if codes.count(a["code"]) == 1 else f"{a['code']}:{a['assets'][0]}", **a} for a in alerts]


# ---------- benchmarks ----------


def cdi_return(rates: list[tuple[date, float]], window: Window) -> dict:
    """CDI compounded over the business days from the start (included) to the end (excluded)."""
    days = [rate for day, rate in rates if window.start <= day < window.end]
    growth = 1.0
    for rate in days:
        growth *= 1 + rate / 100
    return {
        "return_pct": _pp(growth - 1),
        "business_days": len(days),
        "source": "Banco Central, SGS series 12 (CDI daily rate)",
    }


def ibovespa_return(closes: dict[date, float], window: Window) -> dict:
    """Ibovespa from the close at the window start to the close at its end."""
    start, end = _on_or_before(closes, window.start), _on_or_before(closes, window.end)
    if start is None or end is None:
        raise ValueError(f"Ibovespa close missing near {window.start} or {window.end}")
    return {
        "return_pct": _pp(end[1] / start[1] - 1),
        "start": {"date": start[0].isoformat(), "close": start[1]},
        "end": {"date": end[0].isoformat(), "close": end[1]},
        "source": "Yahoo Finance (^BVSP daily close)",
    }


def latest_published_ipca(
    month_rows: list[tuple[date, float]], twelve_month_rows: list[tuple[date, float]], reference: date
) -> dict:
    """The latest IPCA already published on the reference date.

    The SGS series is indexed by the month the IPCA refers to, not by the day IBGE
    published it, so it already shows April on 7 May even though April came out on
    9 May. A letter dated 7 May may only use what was public on 7 May.
    """

    def public(month_start: date) -> bool:
        """Was this month's IPCA out by the reference date?"""
        following = (month_start.replace(day=28) + timedelta(days=4)).replace(day=1)
        return following.replace(day=IPCA_PUBLIC_FROM_DAY) <= reference

    month, value = max((m, v) for m, v in month_rows if public(m))
    twelve = dict(twelve_month_rows)[month]
    return {
        "month": f"{month:%Y-%m}",
        "month_pct": value,
        "twelve_months_pct": twelve,
        "source": "Banco Central, SGS series 433 and 13522 (IBGE)",
        "rule": f"IPCA of month M counted as public from day {IPCA_PUBLIC_FROM_DAY} of month M+1",
    }


# ---------- positions ----------


def _stock(p: Stock, master_row: dict | None, market: MarketData, window: Window, alerts: list) -> dict:
    """Month of a stock from its B3 daily close at both window edges, applied to the statement value like a fund."""
    closes = market.stock_closes.get(p.ticker, {})
    start, end = _on_or_before(closes, window.start), _on_or_before(closes, window.end)
    if start is None or end is None:
        alerts.append(
            _alert(
                "stock_close_missing",
                "review",
                [p.ticker],
                f"{p.ticker}: fechamento da B3 não encontrado no início ou no fim do mês "
                "(confira yahoo_symbol em config/asset_master.csv). Rendimento do mês não calculado.",
            )
        )
        return {"return_source": None, "return_note": "B3 close missing"}

    month_return = end[1] / start[1] - 1
    if abs(month_return) * 100 >= LARGE_MOVE_PCT:
        alerts.append(
            _alert(
                "large_monthly_move",
                "review",
                [p.ticker],
                f"{p.ticker} {br.pct(_pp(month_return), 1, signed=True)} no mês pelo fechamento da B3 "
                f"({br.day(start[0])} a {br.day(end[0])}). Confirmar antes de enviar.",
            )
        )
    if master_row and master_row["current_ticker"] and master_row["current_ticker"] != p.ticker:
        alerts.append(
            _alert(
                "ticker_changed", "info", [p.ticker], f"{p.ticker} hoje negocia como {master_row['current_ticker']}."
            )
        )
    start_value = p.position_value / (1 + month_return)
    row = {
        "month_start_value": _money(start_value),
        "month_pnl": _money(p.position_value - start_value),
        "month_return_pct": _pp(month_return),
        "return_source": "B3 daily close (Yahoo Finance)",
        "closes": {
            "start": {"date": start[0].isoformat(), "close": start[1]},
            "end": {"date": end[0].isoformat(), "close": end[1]},
            "note": "Yahoo adjusts past closes for later splits; the month return is the same.",
        },
    }
    if p.ticker in market.price_file:
        current, last_month = market.price_file[p.ticker]
        row["price_file"] = {"last_month": last_month, "current": current, "return_pct": _pp(current / last_month - 1)}
    return row


def _fund(p: Fund, master_row: dict | None, market: MarketData, window: Window, alerts: list) -> dict:
    """Month of a fund from its CVM daily quota; without a confirmed CNPJ, no return and an alert."""
    cnpj = master_row["cnpj"] if master_row else ""
    if not cnpj:
        alerts.append(
            _alert(
                "fund_without_cnpj",
                "review",
                [p.name],
                f"{p.name}: sem CNPJ confirmado no cadastro de ativos, então o rendimento "
                "do mês não foi calculado. Informar o CNPJ em config/asset_master.csv.",
            )
        )
        return {"return_source": None, "return_note": "no confirmed CNPJ"}

    if master_row.get("cvm_report") == "fidc_monthly":
        return _fidc(p, cnpj, master_row, market, window, alerts)
    quotas = market.fund_quotas.get(cnpj, {})
    start, end = _on_or_before(quotas, window.start), _on_or_before(quotas, window.end)
    if start is None or end is None:
        alerts.append(
            _alert(
                "fund_quota_missing",
                "review",
                [p.name],
                f"{p.name}: cota da CVM não encontrada no início ou no fim do mês "
                f"(CNPJ {cnpj}). Rendimento do mês não calculado. {master_row.get('advisor_note', '')}".strip(),
            )
        )
        return {"cnpj": cnpj, "return_source": None, "return_note": "CVM quota missing"}

    month_return = end[1] / start[1] - 1
    start_value = p.position_value / (1 + month_return)
    return {
        "cnpj": cnpj,
        "month_start_value": _money(start_value),
        "month_pnl": _money(p.position_value - start_value),
        "month_return_pct": _pp(month_return),
        "return_source": "CVM daily quota",
        "quotas": {
            "start": {"date": start[0].isoformat(), "quota": start[1]},
            "end": {"date": end[0].isoformat(), "quota": end[1]},
        },
    }


def _fidc(p: Fund, cnpj: str, master_row: dict, market: MarketData, window: Window, alerts: list) -> dict:
    """Month of a FIDC from the return in its CVM monthly report: it publishes no daily quota.

    Decision of Guilherme (18/12/2026): the report's month stands in for the window,
    each day moved to the end of its own month (30/04 for 07/04, 31/05 for 07/05).
    Only the reported return is used: the report rounds the quota to 2 decimals
    (Brave: 1,78 -> 1,80 is +1,12%, and the fund reported +1,29%). With no report yet,
    or more than one sub-class with quotas (which one does the client hold?), the fund
    stays without a month return, as any fund without a quota.
    """
    report = market.fidc_reports.get(cnpj)
    held = [s for s in report["subclasses"] if s["quotas"] > 0] if report else []
    if len(held) != 1:
        why = "sem informe mensal da CVM para o mês" if not report else "mais de uma subclasse com cotas no informe"
        alerts.append(
            _alert(
                "fund_quota_missing",
                "review",
                [p.name],
                f"{p.name}: FIDC (CNPJ {cnpj}) {why}. Rendimento do mês não calculado. "
                f"{master_row.get('advisor_note', '')}".strip(),
            )
        )
        return {"cnpj": cnpj, "return_source": None, "return_note": "FIDC monthly report missing"}

    sub = held[0]
    end = date.fromisoformat(report["date"])
    start = end.replace(day=1) - timedelta(days=1)  # the last day of the month before
    start_value = p.position_value / (1 + sub["return_pct"] / 100)
    alerts.append(
        _alert(
            "fund_monthly_report",
            "review",
            [p.name],
            f"{p.name} é um FIDC e não tem cota diária na CVM. O rendimento do mês "
            f"({br.pct(sub['return_pct'], 2, signed=True)}) é o do informe mensal da CVM de {br.day(start)} a "
            f"{br.day(end)} ({sub['name']}), usado no lugar de {br.day(window.start)} a {br.day(window.end)}. "
            f"{master_row.get('advisor_note', '')}".strip(),
        )
    )
    return {
        "cnpj": cnpj,
        "month_start_value": _money(start_value),
        "month_pnl": _money(p.position_value - start_value),
        "month_return_pct": sub["return_pct"],
        "return_source": "CVM FIDC monthly report",
        "fidc_report": {
            "start": start.isoformat(),
            "end": end.isoformat(),
            "subclass": sub["name"],
            "stands_in_for": {"start": window.start.isoformat(), "end": window.end.isoformat()},
            "rule": "Each window day moves to the end of its own month (decision of 18/12/2026).",
        },
    }


def _bond(p: FixedIncome, reference: date, alerts: list) -> dict:
    """Bonds have no public daily price: no month return. A matured bond gets an alert."""
    if p.maturity_date and date.fromisoformat(p.maturity_date) < reference:
        alerts.append(
            _alert(
                "matured_bond",
                "review",
                [p.name],
                f"{p.name} venceu em {br.day(date.fromisoformat(p.maturity_date))} e ainda aparece "
                f"no extrato com {br.brl(p.position_value)}. Confirmar onde está esse dinheiro "
                "(resgate, reaplicação ou saldo) antes de citar na carta.",
            )
        )
        return {"return_source": None, "return_note": "matured before the reference date"}
    return {"return_source": None, "return_note": "no public daily price for this bond"}


def position_metrics(s: Statement, master: dict, market: MarketData, window: Window, alerts: list) -> list[dict]:
    """One row per asset of the statement: class, value, share of equity and month return when there is one."""
    rows = []
    for section, _, positions in s.sections():
        for p in positions:
            name = asset_name(p)
            master_row = master.get(name)
            if master_row is None:
                alerts.append(
                    _alert(
                        "asset_not_in_master",
                        "review",
                        [name],
                        f"{name} não está em config/asset_master.csv: classe do ativo desconhecida.",
                    )
                )
            row = {
                "name": name,
                "kind": KIND[section],
                "asset_class": master_row["asset_class"] if master_row else "unclassified",
                "sub_class": master_row["sub_class"] if master_row else None,
                "private_credit": bool(master_row) and master_row["private_credit"] == "yes",
                "value": p.position_value,
                "share_of_equity_pct": _pp(p.position_value / s.total_equity),
            }
            if section == "stocks":
                row.update(_stock(p, master_row, market, window, alerts))
            elif section == "funds":
                row.update(_fund(p, master_row, market, window, alerts))
            else:
                row.update(_bond(p, window.end, alerts))
            rows.append(row)
    return rows


def _group(rows: list[dict]) -> dict | None:
    """Month return of a group of assets (those with a return), weighted by their value at the start."""
    with_return = [r for r in rows if r.get("month_pnl") is not None]
    if not with_return:
        return None
    start = sum(r["month_start_value"] for r in with_return)
    pnl = sum(r["month_pnl"] for r in with_return)
    return {
        "return_pct": _pp(pnl / start),
        "pnl": _money(pnl),
        "start_value": _money(start),
        "value": _money(sum(r["value"] for r in with_return)),
        "assets": len(with_return),
    }


def _stale_quotes(s: Statement, window: Window) -> list[dict]:
    """Alert when the statement's fund quotes are older than the month analyzed."""
    stale = [
        (f.name, f.quote_date) for f in s.funds if f.quote_date and date.fromisoformat(f.quote_date) < window.start
    ]
    if not stale:
        return []
    dates = sorted({d for _, d in stale})
    span = br.day(date.fromisoformat(dates[0])) + (
        f" a {br.day(date.fromisoformat(dates[-1]))}" if len(dates) > 1 else ""
    )
    return [
        _alert(
            "stale_statement_quote",
            "review",
            [name for name, _ in stale],
            f"{len(stale)} fundos do extrato estão com a data da cota de {span}, antes do início do mês "
            f"analisado ({br.day(window.start)}). Os valores do extrato podem estar desatualizados.",
        )
    ]


def _price_file_gaps(positions: list[dict], window: Window) -> list[dict]:
    """One alert listing the stocks whose month in the case price file differs from the B3 close."""
    gaps = [
        p
        for p in positions
        if "price_file" in p and abs(p["price_file"]["return_pct"] - p["month_return_pct"]) > PRICE_FILE_GAP_PP
    ]
    if not gaps:
        return []
    listed = "; ".join(
        f"{p['name']} {br.pct(p['price_file']['return_pct'], 1, signed=True)} no arquivo "
        f"(de {br.brl(p['price_file']['last_month'])} para {br.brl(p['price_file']['current'])}), "
        f"{br.pct(p['month_return_pct'], 1, signed=True)} na B3"
        for p in gaps
    )
    return [
        _alert(
            "price_file_differs",
            "review",
            [p["name"] for p in gaps],
            f"O arquivo de preços do case dá outro mês para as ações: {listed}. A carta usa o fechamento "
            f"da B3 de {br.day(window.start)} a {br.day(window.end)}, como a cota dos fundos.",
        )
    ]


# ---------- the whole month ----------


def compute_metrics(s: Statement, master: dict, market: MarketData, reference: date) -> dict:
    """The whole month, with no network: what metrics.json holds.

    Args:
        s: the statement, as checked in step 1.
        master: the asset master (class, CNPJ, ticker changes).
        market: prices, quotas and rates for the window.
        reference: the letter's date.
    """
    window = month_window(reference)
    alerts = []
    if s.snapshot_date != reference.isoformat():
        alerts.append(
            _alert(
                "statement_date_differs",
                "review",
                [],
                f"O extrato é de {br.day(date.fromisoformat(s.snapshot_date))}, e a carta é de {br.day(reference)}.",
            )
        )
    positions = position_metrics(s, master, market, window, alerts)
    alerts += _price_file_gaps(positions, window)
    alerts += _stale_quotes(s, window)

    cdi = cdi_return(market.cdi_daily, window)
    ibovespa = ibovespa_return(market.ibovespa, window)
    stocks = _group([r for r in positions if r["kind"] == "stock"])
    funds = _group([r for r in positions if r["kind"] == "fund"])
    covered = _group(positions)
    if covered is None:
        raise ValueError("No asset has a month return: check the asset master and the public data")
    covered["share_of_invested_pct"] = _pp(covered["value"] / s.total_invested)
    # Where the month's result came from: in a month with a gain, each asset's share of the gain;
    # in a month with a loss, each losing asset's share of the loss. A gain as a "share of the
    # loss" reads backwards, so it gets none. (Found with the test client beatriz: without a
    # share, the letter called PETR4 "most of the month's fall" when it was 36% of it.)
    for r in positions:
        pnl = r.get("month_pnl")
        if pnl is not None and (covered["pnl"] > 0 or (covered["pnl"] < 0 and pnl < 0)):
            r["contribution_pct"] = _pp(pnl / covered["pnl"])
    covered["without_return"] = [
        {"name": r["name"], "value": r["value"], "reason": r["return_note"]}
        for r in positions
        if r.get("month_pnl") is None
    ]

    classes = ["fixed_income", "multimarket", "equity", "unclassified"]
    allocation = [
        {"asset_class": c, "value": _money(sum(r["value"] for r in positions if r["asset_class"] == c))}
        for c in classes
    ]
    allocation.append({"asset_class": "cash", "value": s.cash_available})
    allocation = [dict(a, share_of_equity_pct=_pp(a["value"] / s.total_equity)) for a in allocation if a["value"]]

    largest = max(positions, key=lambda r: r["value"])
    private_credit = sum(r["value"] for r in positions if r["private_credit"])

    return {
        "reference_date": reference.isoformat(),
        "window": {
            "start": window.start.isoformat(),
            "end": window.end.isoformat(),
            "assumption": "One month back from the reference date: the case does not say which month.",
        },
        "totals": {"equity": s.total_equity, "invested": s.total_invested, "cash": s.cash_available},
        "month": {"stocks": stocks, "funds": funds, "all_with_data": covered},
        "benchmarks": {
            "cdi": cdi,
            "ibovespa": ibovespa,
            "ipca": latest_published_ipca(market.ipca_month, market.ipca_12m, reference),
        },
        "comparisons": {
            "all_with_data_minus_cdi_pp": round(covered["return_pct"] - cdi["return_pct"], 4),
            "stocks_minus_ibovespa_pp": round(stocks["return_pct"] - ibovespa["return_pct"], 4) if stocks else None,
            "note": "Only for the same window. The latest IPCA refers to another month, so it is not subtracted.",
        },
        "allocation": allocation,
        "concentration": {
            "largest_position": {
                "name": largest["name"],
                "value": largest["value"],
                "share_of_equity_pct": largest["share_of_equity_pct"],
            },
            "private_credit_value": _money(private_credit),
            "private_credit_share_of_equity_pct": _pp(private_credit / s.total_equity),
        },
        "cash": {
            "value": s.cash_available,
            "share_of_equity_pct": _pp(s.cash_available / s.total_equity),
            "cdi_income_missed": _money(s.cash_available * cdi["return_pct"] / 100),
            "note": "What the idle balance would have earned at 100% of the CDI in the window, before taxes.",
        },
        "positions": positions,
        "alerts": with_ids(alerts),
    }


def build_metrics(portfolio_file: Path, reference: date, price_file: Path | None, out_dir: Path) -> Path:
    """Read portfolio.json, gather the market data (cached) and write out_dir/metrics.json.

    Args:
        portfolio_file: portfolio.json of step 1.
        reference: the letter's date.
        price_file: the case price file for that date, if there is one (only compared).
        out_dir: the client's output folder for the month.
    """
    statement = Statement.model_validate(read_json(portfolio_file)["statement"])
    master = load_asset_master()
    market = load_market_data(month_window(reference), master, price_file)
    out = out_dir / "metrics.json"
    write_json(out, compute_metrics(statement, master, market, reference))
    return out
