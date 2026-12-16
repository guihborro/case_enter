"""Brazilian number and date formats, used in every text a person reads."""

from datetime import date


def number(value: float, decimals: int = 2) -> str:
    """1234.5 -> '1.234,50'"""
    text = f"{value:,.{decimals}f}"
    return text.replace(",", "_").replace(".", ",").replace("_", ".")


def brl(value: float) -> str:
    """1234.5 -> 'R$ 1.234,50'; -10 -> '-R$ 10,00'"""
    return f"{'-' if value < 0 else ''}R$ {number(abs(value))}"


def pct(value: float, decimals: int = 2, signed: bool = False) -> str:
    """Percentage points: 3.3 -> '3,30%'; signed: '+3,30%'"""
    sign = "+" if signed and value > 0 else ""
    return f"{sign}{number(value, decimals)}%"


def day(value: date) -> str:
    """date(2025, 5, 7) -> '07/05/2025'"""
    return value.strftime("%d/%m/%Y")


MONTHS = [
    "janeiro", "fevereiro", "março", "abril", "maio", "junho",
    "julho", "agosto", "setembro", "outubro", "novembro", "dezembro",
]  # fmt: skip


def month_year(value: date) -> str:
    """date(2025, 5, 7) -> 'maio de 2025'"""
    return f"{MONTHS[value.month - 1]} de {value.year}"
