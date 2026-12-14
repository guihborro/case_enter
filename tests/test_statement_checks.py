"""The checks must accept the hand-made correct extraction (the golden file) and
reject the mistakes an LLM makes when reading a flattened PDF table. Several of
these mistakes were made by the real model on Albert's statement."""

import json
from pathlib import Path

import pytest

from src.ingest.statement_checks import run_all_checks
from src.ingest.statement_schema import Statement

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = ROOT / "tests" / "fixtures" / "albert_statement.json"
SOURCE = ROOT / "data" / "clients" / "albert" / "statement.txt"

NUMBERS_CHECK = "every number is written in the statement, and used at most as often"
DATES_CHECK = "every date is written in the statement, and used at most as often"


@pytest.fixture
def source_text():
    return SOURCE.read_text(encoding="utf-8")


@pytest.fixture
def golden():
    return json.loads(GOLDEN.read_text(encoding="utf-8"))


def failed(data, source_text):
    checks = run_all_checks(Statement.model_validate(data), source_text)
    return [c.name for c in checks if not c.passed]


def row(data, section, name):
    id_field = "ticker" if section == "stocks" else "name"
    return next(r for r in data[section] if r[id_field] == name)


def test_golden_extraction_passes_every_check(golden, source_text):
    assert failed(golden, source_text) == []


def test_misread_digit_in_a_total_is_caught(golden, source_text):
    # The real model read R$60,311.79 as 60,611.79.
    golden["stocks_total"]["value"] = 60611.79
    failures = failed(golden, source_text)
    assert "stocks: positions add up to the section total" in failures
    assert NUMBERS_CHECK in failures


def test_value_copied_into_a_second_asset_is_caught(golden, source_text):
    # The real model also copied the bond position into a second field.
    golden["funds"][0]["net_value"] = golden["fixed_income"][0]["position_value"]
    assert NUMBERS_CHECK in failed(golden, source_text)


def test_date_copied_into_a_second_asset_is_caught(golden, source_text):
    row(golden, "funds", "Trend Investback FIC FIRF Simples")["quote_date"] = "2024-04-04"
    assert failed(golden, source_text) == [DATES_CHECK]


def test_value_read_from_the_wrong_row_is_caught(golden, source_text):
    # Swapping two funds' invested values keeps every number written once and
    # every total intact; only the row consistency check notices.
    riza = row(golden, "funds", "Riza Lotus Plus Advisory FIC FIRF REF DI CP")
    brave = row(golden, "funds", "Brave I FIC FIM CP")
    riza["invested_value"], brave["invested_value"] = brave["invested_value"], riza["invested_value"]
    assert sorted(failed(golden, source_text)) == [
        "Brave I FIC FIM CP: reported return = position / invested - 1",
        "Riza Lotus Plus Advisory FIC FIRF REF DI CP: reported return = position / invested - 1",
    ]


def test_invented_value_is_caught(golden, source_text):
    row(golden, "funds", "Trend Investback FIC FIRF Simples")["net_value"] = 300.00
    assert failed(golden, source_text) == [NUMBERS_CHECK]


def test_missing_position_is_caught(golden, source_text):
    golden["funds"] = [f for f in golden["funds"] if f["name"] != "Ibiuna Hedge ST Advisory FIC FIM"]
    assert "funds: positions add up to the section total" in failed(golden, source_text)


def test_missing_required_field_is_caught(golden, source_text):
    row(golden, "stocks", "MRFG3")["quantity"] = None
    assert "MRFG3: required fields present" in failed(golden, source_text)


def test_name_not_in_the_statement_is_caught(golden, source_text):
    row(golden, "stocks", "ARZZ3")["ticker"] = "AZZA3"  # right in the real world, not what the statement says
    assert "every name is written in the statement" in failed(golden, source_text)
