"""Write the statement of Beatriz, a made-up test client, in the layout of the case's statement.

The case has one client (Albert, moderate profile). This second client exists to show
that the same pipeline serves another client and another profile by configuration
alone, and to exercise what Albert's month never does: a month with losses.

What is real and what is made up:
  - made up: the client, the account, the quantities, the average prices, the
    investment dates and the amounts invested in each fund;
  - real: the assets, every stock's last price (the B3 close of 07/05/2025, from
    Yahoo Finance) and the funds (CNPJs in config/asset_master.csv), so step 2 finds
    real public data and the month is the real one.
Every total, allocation and return is computed here, the way the statement shows them,
so step 1's checks (sums, allocations, quantity x price, return since purchase) can pass.

Usage:
    python scripts/build_test_client.py      # writes data/clients/beatriz/statement.txt
"""

import sys
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.paths import CLIENTS_DIR  # noqa: E402

CLIENT = "beatriz"
HEADER = "Beatriz Lima, este é o seu patrimônio"
ACCOUNT_LINE = "Conta: 815302 | 07/05/2025, 18:52"
ADVISOR = ("A7699", "Antonio Bicudo")  # the case's advisor: one advisor, many clients
CASH = Decimal("31862.47")
FUND_TAX = Decimal("0.15")  # income tax on a fund's gain, shown in "Valor líquido"

# ticker, quantity, last price (B3 close on 07/05/2025), average price, investment date
STOCKS = [
    ("PETR4", 2500, "30.29", "35.60", "14/03/2024"),
    ("WEGE3", 950, "41.95", "38.10", "10/08/2023"),
    ("RADL3", 1900, "16.25", "24.75", "05/02/2024"),
    ("MGLU3", 3300, "8.13", "12.40", "05/02/2024"),
    ("TOTS3", 700, "37.17", "29.60", "21/11/2023"),
]
# Funds in the statement's groups: name, position, invested, investment date, quota date
FUND_GROUPS = [
    [("Opportunity Capital FIF Ações", "52418.36", "48000.00", "12/06/2023", "07/05/2025")],
    [
        ("JGP Strategy Advisory FIC FIM", "35906.12", "33500.00", "20/09/2023", "07/05/2025"),
        ("PIMCO Income Dólar FIC FIM IE", "26384.90", "28000.00", "03/12/2024", "07/05/2025"),
    ],
]
# name, position at market, invested, investment date, rate, application date, maturity
BONDS = [
    (
        "CDB BANCO BTG PACTUAL S.A. - JAN/2027",
        "32147.85",
        "28000.00",
        "18/01/2024",
        "102% CDI",
        "18/01/2024",
        "18/01/2027",
    )
]

CENT = Decimal("0.01")


def cents(value: Decimal) -> Decimal:
    """Round to cents, as a statement does."""
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def usd_style(value: Decimal) -> str:
    """'R$27,812.04': how the statement writes positions and totals."""
    return f"R${value:,.2f}"


def br_money(value: Decimal) -> str:
    """'R$ 83.267,36': how the statement writes prices and invested amounts."""
    return "R$ " + f"{value:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")


def pct(part: Decimal, whole: Decimal) -> str:
    """'8.91%': allocations, with a decimal point."""
    return f"{cents(100 * part / whole)}%"


def br_return(ratio: Decimal) -> str:
    """'-41,70%': returns, with a decimal comma."""
    return f"{cents(100 * ratio)}%".replace(".", ",")


def statement_text() -> str:
    """The statement, line by line, in the order the case's PDF text comes out."""
    stocks = [(t, q, Decimal(p), Decimal(a), d, cents(q * Decimal(p))) for t, q, p, a, d in STOCKS]
    funds = [[(n, Decimal(v), Decimal(i), d, qd) for n, v, i, d, qd in group] for group in FUND_GROUPS]
    bonds = [(n, Decimal(v), Decimal(i), d, r, ad, m) for n, v, i, d, r, ad, m in BONDS]
    stocks_total = sum(s[5] for s in stocks)
    funds_total = sum(f[1] for group in funds for f in group)
    bonds_total = sum(b[1] for b in bonds)
    invested = stocks_total + funds_total + bonds_total
    equity = invested + CASH

    lines = [HEADER, "Total investido", "Saldo Disponível", usd_style(equity), usd_style(invested), usd_style(CASH)]
    lines += ["Ações\n" + pct(stocks_total, invested), "Posição", "% Alocação", "Rentabilidade (%)"]
    for ticker, _, last, avg, _, value in stocks:
        lines += [ticker, usd_style(value), pct(value, invested), br_return(last / avg - 1)]
    lines += ["Fundos de Investimentos\n" + pct(funds_total, invested)]
    for group in funds:
        lines += ["Posição", "% Alocação", "Rentabilidade"]
        for name, value, paid, _, _ in group:
            lines += [name, usd_style(value), pct(value, invested), br_return(value / paid - 1)]
    lines += ["Renda Fixa\n" + pct(bonds_total, invested)]
    for name, value, paid, *_ in bonds:
        lines += [name, "Posição a mercado", "% Alocação", "Valor aplicado"]
        lines += [usd_style(value), pct(value, invested), br_money(paid)]
    lines += [ACCOUNT_LINE, "Código do Assessor\n" + ADVISOR[0], "Nome do assessor\n" + ADVISOR[1]]

    lines += [usd_style(stocks_total), "Data do investimento", "Preço médio", "Último preço (R$)", "Qtd. total"]
    for _, quantity, last, avg, day, _ in stocks:
        lines += [day, br_money(avg), br_money(last), str(quantity)]
    lines += [usd_style(funds_total)]
    for group in funds:
        lines += ["Data do investimento", "Valor aplicado", "Valor líquido", "Data da cota"]
        for _, value, paid, day, quota_day in group:
            net = value - cents(FUND_TAX * (value - paid)) if value > paid else value
            lines += [day, br_money(paid), br_money(net), quota_day]
    lines += [usd_style(bonds_total), "Data do investimento", "Taxa a mercado", "Data aplicação", "Data vencimento"]
    for _, _, _, day, rate, applied, maturity in bonds:
        lines += [day, rate, applied, maturity]
    return "\n\n".join(lines) + "\n"


if __name__ == "__main__":
    path = CLIENTS_DIR / CLIENT / "statement.txt"
    path.write_text(statement_text(), encoding="utf-8", newline="\n")
    print(f"Wrote {path}")
