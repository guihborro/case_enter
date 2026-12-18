"""Public market data, downloaded once and cached in data/external/.

Sources (all official or the usual public source):
  - Banco Central (SGS API): CDI daily rate (series 12), IPCA monthly (433)
    and IPCA over 12 months (13522).
  - Yahoo Finance (yfinance): Ibovespa daily closes (^BVSP).
  - CVM open data: daily quota of every fund (inf_diario_fi_YYYYMM.zip), and the
    monthly report of every FIDC, which publishes no daily quota (inf_mensal_fidc_YYYYMM.zip).
  - Tesouro Transparente: the buy rate of each Tesouro Direto bond, every day
    (PrecoTaxaTesouroDireto.csv).

The cache makes reruns fast, works offline and keeps the numbers of a letter
stable: delete data/external/ to download again.
"""

import csv
import io
import json
import zipfile
from datetime import date, timedelta

import requests

from src.paths import EXTERNAL_CACHE_DIR as CACHE

HEADERS = {"User-Agent": "monthly-letter-poc/1.0"}

SGS_CDI_DAILY = 12
SGS_IPCA_MONTH = 433
SGS_IPCA_12M = 13522
TESOURO_RATES_URL = (
    "https://www.tesourotransparente.gov.br/ckan/dataset/df56aa42-484a-4a59-8184-7676580c81e3/"
    "resource/796d2059-14e9-44e3-80c9-2d9e30b405c1/download/PrecoTaxaTesouroDireto.csv"
)


def _download(url: str, timeout: int = 120) -> bytes:
    """The body of a public URL; raises on an HTTP error."""
    response = requests.get(url, headers=HEADERS, timeout=timeout)
    response.raise_for_status()
    return response.content


def bcb_series(code: int, start: date, end: date) -> list[tuple[date, float]]:
    """(date, value) of a Banco Central SGS series between two dates, inclusive."""
    path = CACHE / "bcb" / f"sgs_{code}_{start}_{end}.json"
    if not path.exists():
        url = (
            f"https://api.bcb.gov.br/dados/serie/bcdata.sgs.{code}/dados?formato=json"
            f"&dataInicial={start:%d/%m/%Y}&dataFinal={end:%d/%m/%Y}"
        )
        data = json.loads(_download(url))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, indent=1), encoding="utf-8")
    rows = json.loads(path.read_text(encoding="utf-8"))
    parse = lambda text: date(int(text[6:10]), int(text[3:5]), int(text[0:2]))  # noqa: E731 (dd/mm/yyyy)
    return [(parse(row["data"]), float(row["valor"])) for row in rows]


def yahoo_closes(symbol: str, start: date, end: date) -> dict[date, float]:
    """Daily closes of a Yahoo Finance symbol between two dates, inclusive."""
    path = CACHE / "yahoo" / f"{symbol.replace('^', '')}_{start}_{end}.csv"
    if not path.exists():
        import yfinance as yf  # imported here: only needed when the cache is empty

        history = yf.Ticker(symbol).history(start=start, end=end + timedelta(days=1), auto_adjust=False)
        if history.empty:
            raise RuntimeError(f"Yahoo Finance returned no data for {symbol} from {start} to {end}")
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["date", "close"])
            for timestamp, close in history["Close"].items():
                writer.writerow([timestamp.date().isoformat(), f"{close:.2f}"])
    with path.open(encoding="utf-8") as f:
        return {date.fromisoformat(row["date"]): float(row["close"]) for row in csv.DictReader(f)}


def cvm_quotas(cnpjs: set[str], months: set[str]) -> dict[str, dict[date, float]]:
    """Daily quota of each fund (CNPJ as 00.000.000/0000-00) in the given months (YYYYMM)."""
    quotas = {cnpj: {} for cnpj in cnpjs}
    for month in sorted(months):
        path = CACHE / "cvm" / f"inf_diario_fi_{month}.zip"
        if not path.exists():
            url = f"https://dados.cvm.gov.br/dados/FI/DOC/INF_DIARIO/DADOS/inf_diario_fi_{month}.zip"
            content = _download(url, timeout=300)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
        with zipfile.ZipFile(path) as archive:
            for name in archive.namelist():
                with archive.open(name) as raw:
                    for row in csv.DictReader(io.TextIOWrapper(raw, encoding="latin-1"), delimiter=";"):
                        # Files before CVM Resolution 175 name the column CNPJ_FUNDO.
                        cnpj = row.get("CNPJ_FUNDO_CLASSE") or row.get("CNPJ_FUNDO")
                        # A fund with sub-classes reports one row per sub-class; we use the class row.
                        if cnpj in quotas and not row.get("ID_SUBCLASSE"):
                            quotas[cnpj][date.fromisoformat(row["DT_COMPTC"])] = float(row["VL_QUOTA"])
    return quotas


def _fidc_table(archive: zipfile.ZipFile, table: str, month: str, cnpjs: set[str]) -> list[dict]:
    """The rows of one table of a FIDC monthly report that belong to the given funds."""
    with archive.open(f"inf_mensal_fidc_tab_{table}_{month}.csv") as raw:
        rows = csv.DictReader(io.TextIOWrapper(raw, encoding="latin-1"), delimiter=";")
        return [row for row in rows if (row.get("CNPJ_FUNDO_CLASSE") or row.get("CNPJ_FUNDO")) in cnpjs]


def cvm_fidc_month(cnpjs: set[str], month: str) -> dict[str, dict]:
    """The monthly report of each FIDC (CNPJ as 00.000.000/0000-00) for one month (YYYYMM).

    A FIDC publishes no daily quota. Once a month it reports, for each sub-class,
    how many quotas there are (table X_2) and the month's return in % (table X_3).
    The fund has 15 days after the month to send it, so a month not published yet
    answers 404 and returns {}: the fund is then left without a month return.

    Returns CNPJ -> {"date": last day of the month (ISO),
                     "subclasses": [{"name", "quotas", "return_pct"}, ...]}.
    """
    path = CACHE / "cvm" / f"inf_mensal_fidc_{month}.zip"
    if not path.exists():
        url = f"https://dados.cvm.gov.br/dados/FIDC/DOC/INF_MENSAL/DADOS/inf_mensal_fidc_{month}.zip"
        try:
            content = _download(url, timeout=300)
        except requests.HTTPError as error:
            if error.response is not None and error.response.status_code == 404:
                return {}
            raise
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    with zipfile.ZipFile(path) as archive:
        quotas = _fidc_table(archive, "X_2", month, cnpjs)
        returns = _fidc_table(archive, "X_3", month, cnpjs)
    cnpj_of = lambda row: row.get("CNPJ_FUNDO_CLASSE") or row.get("CNPJ_FUNDO")  # noqa: E731
    reports = {}
    for row in quotas:
        report = reports.setdefault(cnpj_of(row), {"date": row["DT_COMPTC"], "subclasses": []})
        month_return = next(
            float(r["TAB_X_VL_RENTAB_MES"])
            for r in returns
            if cnpj_of(r) == cnpj_of(row) and r["TAB_X_CLASSE_SERIE"] == row["TAB_X_CLASSE_SERIE"]
        )
        report["subclasses"].append(
            {"name": row["TAB_X_CLASSE_SERIE"], "quotas": float(row["TAB_X_QT_COTA"]), "return_pct": month_return}
        )
    return reports


def yahoo_stock_facts(symbol: str) -> dict:
    """First trading day on Yahoo and the date of every dividend or JCP payment.

    The cache holds the full history as downloaded; callers must ignore anything
    after their reference date.
    """
    path = CACHE / "yahoo" / f"facts_{symbol}.json"
    if not path.exists():
        import yfinance as yf

        ticker = yf.Ticker(symbol)
        history = ticker.history(period="max", auto_adjust=False)
        if history.empty:
            raise RuntimeError(f"Yahoo Finance returned no history for {symbol}")
        facts = {
            "symbol": symbol,
            "first_trade": history.index[0].date().isoformat(),
            "dividend_dates": [ts.date().isoformat() for ts in ticker.dividends.index],
        }
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(facts, indent=1), encoding="utf-8")
    return json.loads(path.read_text(encoding="utf-8"))


def tesouro_offers(day: date) -> list[dict]:
    """Every Tesouro Direto bond on sale on a day, with its maturity and buy rate (% a year).

    The official file holds the whole history (every bond, every day); only the
    day asked for is kept in the cache. A bond with no buy rate that day was not
    on sale, so it is left out.
    """
    path = CACHE / "tesouro" / f"offers_{day}.json"
    if not path.exists():
        text = _download(TESOURO_RATES_URL, timeout=300).decode("latin-1")
        wanted = f"{day:%d/%m/%Y}"
        offers = [
            {
                "type": row["Tipo Titulo"],
                "maturity": "-".join(reversed(row["Data Vencimento"].split("/"))),  # dd/mm/yyyy -> ISO
                "buy_rate_pct": float(row["Taxa Compra Manha"].replace(",", ".")),
            }
            for row in csv.DictReader(io.StringIO(text), delimiter=";")
            if row["Data Base"] == wanted and float(row["Taxa Compra Manha"].replace(",", ".") or 0) > 0
        ]
        if not offers:
            raise RuntimeError(f"Tesouro Transparente has no bond on sale on {wanted}")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(offers, indent=1), encoding="utf-8")
    return json.loads(path.read_text(encoding="utf-8"))
