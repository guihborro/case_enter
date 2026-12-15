"""Checks that the extracted statement is complete and faithful to the source text.

The LLM reads the statement; these checks decide whether we trust what it read.
Three kinds of check:
  1. Totals: positions add up to their section, sections to the invested total,
     invested + cash to total equity. A misread or missing value breaks a sum.
  2. Consistency: each row agrees with itself (quantity x price = position;
     the reported return = return since purchase). A value read from the wrong
     row breaks this even when the totals still add up.
  3. Provenance: every number, date and name extracted is written in the
     statement, and no number or date is used more times than it is written.
     The model can neither invent a value nor copy one into a second asset.
If any check fails, the pipeline stops: no letter is better than a wrong letter.
"""

import re
from collections import Counter, defaultdict
from collections.abc import Iterator
from datetime import date

from src.ingest.statement_schema import Statement, asset_name
from src.qa.check import Check
from src.qa.numbers import key, number_counts

MONEY_TOLERANCE = 0.01  # one cent
ALLOCATION_TOLERANCE = 0.01  # allocations are shown with 2 decimals
RETURN_TOLERANCE = 0.05  # returns are shown with 1 or 2 decimals
PRICE_REL_TOLERANCE = 0.001  # the shown price is rounded, so qty x price drifts a little

# Columns the statement always shows for each kind of asset.
REQUIRED_FIELDS = {
    "stocks": ["quantity", "avg_price", "last_price", "reported_return_pct"],
    "funds": ["invested_value", "net_value", "reported_return_pct", "quote_date"],
    "fixed_income": ["invested_value", "maturity_date"],
}
NUMERIC_FIELDS = [
    "position_value",
    "allocation_pct",
    "reported_return_pct",
    "quantity",
    "avg_price",
    "last_price",
    "invested_value",
    "net_value",
]
DATE_FIELDS = ["investment_date", "quote_date", "application_date", "maturity_date"]


def _equal(name: str, actual: float, expected: float, tolerance: float) -> Check:
    """A check that two amounts match within a tolerance, showing both and the difference."""
    diff = actual - expected
    return Check(name, abs(diff) <= tolerance, f"{actual:,.2f} vs {expected:,.2f} (diff {diff:+.4f})")


def check_totals(s: Statement) -> list[Check]:
    """Totals: positions add up to their section, sections to the invested total, invested + cash to equity."""
    checks = []
    for section, total, positions in s.sections():
        if total is None:
            checks.append(
                Check(
                    f"{section}: section total present",
                    not positions,
                    f"{len(positions)} positions but no total" if positions else "no positions",
                )
            )
            continue
        checks.append(
            _equal(
                f"{section}: positions add up to the section total",
                sum(p.position_value for p in positions),
                total.value,
                MONEY_TOLERANCE,
            )
        )
        checks.append(
            _equal(
                f"{section}: section allocation = section / total invested",
                100 * total.value / s.total_invested,
                total.allocation_pct,
                ALLOCATION_TOLERANCE,
            )
        )

    checks.append(
        _equal(
            "sections add up to the total invested",
            sum(total.value for _, total, _ in s.sections() if total),
            s.total_invested,
            MONEY_TOLERANCE,
        )
    )
    checks.append(
        _equal(
            "total invested + cash = total equity", s.total_invested + s.cash_available, s.total_equity, MONEY_TOLERANCE
        )
    )
    return checks


def check_positions(s: Statement) -> list[Check]:
    """Consistency: each row has its required columns and agrees with itself (qty x price, return)."""
    checks = []
    for section, _, positions in s.sections():
        for p in positions:
            name = asset_name(p)
            missing = [field for field in REQUIRED_FIELDS[section] if getattr(p, field) is None]
            checks.append(
                Check(f"{name}: required fields present", not missing, f"missing: {missing}" if missing else "ok")
            )
            if missing:
                continue

            checks.append(
                _equal(
                    f"{name}: allocation = position / total invested",
                    100 * p.position_value / s.total_invested,
                    p.allocation_pct,
                    ALLOCATION_TOLERANCE,
                )
            )

            if section == "stocks":
                implied = p.quantity * p.last_price
                gap = abs(implied - p.position_value) / p.position_value
                checks.append(
                    Check(
                        f"{name}: quantity x last price = position",
                        gap <= PRICE_REL_TOLERANCE,
                        f"{implied:,.2f} vs {p.position_value:,.2f} ({100 * gap:.3f}% apart)",
                    )
                )
                checks.append(
                    _equal(
                        f"{name}: reported return = last price / average price - 1",
                        100 * (p.last_price / p.avg_price - 1),
                        p.reported_return_pct,
                        RETURN_TOLERANCE,
                    )
                )

            if section == "funds":
                checks.append(
                    _equal(
                        f"{name}: reported return = position / invested - 1",
                        100 * (p.position_value / p.invested_value - 1),
                        p.reported_return_pct,
                        RETURN_TOLERANCE,
                    )
                )
    return checks


def _numbers_used(s: Statement) -> Iterator[tuple[str, float]]:
    """(field, number) for every number the extraction took from the statement."""
    for field in ("total_equity", "total_invested", "cash_available"):
        yield field, getattr(s, field)
    for section, total, positions in s.sections():
        if total:
            yield f"{section}_total.value", total.value
            yield f"{section}_total.allocation_pct", total.allocation_pct
        for p in positions:
            for field in NUMERIC_FIELDS:
                value = getattr(p, field, None)
                if value is not None:
                    yield f"{asset_name(p)}.{field}", value


def _dates_used(s: Statement) -> Iterator[tuple[str, str]]:
    """(field, date) for every date the extraction took from the statement."""
    yield "snapshot_date", s.snapshot_date
    for _, _, positions in s.sections():
        for p in positions:
            for field in DATE_FIELDS:
                value = getattr(p, field, None)
                if value is not None:
                    yield f"{asset_name(p)}.{field}", value


def _names_used(s: Statement) -> Iterator[tuple[str, str]]:
    """(field, text) for every name the extraction took from the statement."""
    yield "client_name", s.client_name
    yield "account", s.account
    yield "advisor_name", s.advisor_name
    yield "advisor_code", s.advisor_code
    if s.snapshot_time:
        yield "snapshot_time", s.snapshot_time
    for _, _, positions in s.sections():
        for p in positions:
            yield f"{asset_name(p)}.name", asset_name(p)
            if getattr(p, "rate", None):
                yield f"{asset_name(p)}.rate", p.rate


def _overused(used: list[tuple[str, object]], written: Counter) -> list[str]:
    """Values used more times than they are written, with the fields that use them."""
    fields_by_value = defaultdict(list)
    for field, value in used:
        fields_by_value[value].append(field)
    return [
        f"{value} written {written[value]}x, used in {fields}"
        for value, fields in fields_by_value.items()
        if len(fields) > written[value]
    ]


def _squash(text: str) -> str:
    """Collapse runs of spaces and line breaks, so a name split across lines still matches."""
    return " ".join(text.split())


def check_provenance(s: Statement, source_text: str) -> list[Check]:
    """Provenance: every number, date and name is written in the statement, and used at most as often."""
    numbers = _overused([(f, key(v)) for f, v in _numbers_used(s)], number_counts(source_text))
    dates = _overused(
        [(f, date.fromisoformat(v).strftime("%d/%m/%Y")) for f, v in _dates_used(s)],
        Counter(re.findall(r"\d{2}/\d{2}/\d{4}", source_text)),
    )
    text = _squash(source_text)
    names = [f"{field}={value!r}" for field, value in _names_used(s) if _squash(value) not in text]

    def check(name: str, problems: list[str]) -> Check:
        """A passed check when nothing was found, else a failed one listing it."""
        return Check(name, not problems, f"{problems}" if problems else "ok")

    return [
        check("every number is written in the statement, and used at most as often", numbers),
        check("every date is written in the statement, and used at most as often", dates),
        check("every name is written in the statement", names),
    ]


def run_all_checks(s: Statement, source_text: str) -> list[Check]:
    """Every check on an extracted statement, in the order a person would read them."""
    return check_totals(s) + check_positions(s) + check_provenance(s, source_text)
