"""Step 7 (letter.json -> letter.pdf): the charts, the HTML, the checks on the printed file.

The letter is the canned one of test_letter.py, composed by the real code. The
last two tests print with Chromium (no network); they are skipped if
Playwright's browser is not installed (python -m playwright install chromium).
"""

import html
import json
import re
from dataclasses import asdict
from pathlib import Path

import pytest
from playwright.sync_api import Error as PlaywrightError

from src import format_br as br
from src.letter.compose import compose, plain_text
from src.letter.letter_schema import Letter
from src.qa.numbers import numbers_in_text, numbers_not_in
from src.render.charts import allocation_chart, month_returns_chart, percent
from src.render.html import figures, letter_html, place_figures
from src.render.pdf import RenderRejected, build_pdf, printed_pieces, render_checks
from tests.test_letter import CONFIG, CTX, HIDDEN, MACRO, METRICS, PLAN, V, good_letter
from tests.test_month import REFERENCE

ALLOCATION = PLAN["allocation_after"]


def letter_json(answer: dict | None = None) -> dict:
    """The parts of letter.json that step 7 reads, for the canned letter."""
    blocks = compose(
        Letter.model_validate(answer or good_letter()),
        CONFIG,
        CTX.client_first_name,
        CTX.advisor_name,
        br.day(REFERENCE),
        PLAN,
        METRICS,
        MACRO,
        HIDDEN,
    )
    return {"blocks": blocks, "text": plain_text(blocks), "facts": [asdict(f) for f in CTX.facts]}


def svg_text(svg: str) -> str:
    return " ".join(html.unescape(t) for t in re.findall(r">([^<>]+)</text>", svg))


# ---------- charts ----------


def test_percent_reads_a_fact_back():
    assert percent("+3,02%") == 3.02
    assert percent("-16,38%") == -16.38
    assert percent("1.234,5%") == 1234.5


def test_return_chart_labels_are_the_facts():
    svg = month_returns_chart(V)
    for key in ("month_return", "cdi", "stocks_return", "ibovespa"):
        assert f">{V[key]}</text>" in svg


def test_return_chart_skips_a_pair_without_data():
    svg = month_returns_chart({k: v for k, v in V.items() if k != "ibovespa"})
    assert "Seus investimentos" in svg and "Suas ações" not in svg
    assert month_returns_chart({}) is None


def test_a_negative_return_grows_to_the_left_with_its_label_outside():
    svg = month_returns_chart({"month_return": "-2,00%", "cdi": "1,00%"})
    assert 'text-anchor="end" dominant-baseline="central">-2,00%</text>' in svg


def test_allocation_chart_shows_today_and_after_for_each_class():
    svg = allocation_chart(V, ALLOCATION)
    for name in ("fixed_income", "multimarket", "equity", "cash"):
        assert f">{V[f'class_{name}']}</text>" in svg and f">{V[f'after_{name}']}</text>" in svg


def test_an_unchanged_class_has_one_dot_and_one_label():
    svg = allocation_chart({"class_cash": "10,0%", "after_cash": "10,0%"}, {"cash": {"band_pct": [0, 5]}})
    assert svg.count("<circle") == 2 + 1  # two in the legend, one for the class
    assert svg.count(">10,0%</text>") == 1


def test_no_plan_no_allocation_chart():
    assert allocation_chart({"class_cash": "10,0%"}, ALLOCATION) is None


def test_every_number_in_the_charts_is_a_fact():
    facts = numbers_in_text(" ".join(V.values()))
    for svg in (month_returns_chart(V), allocation_chart(V, ALLOCATION)):
        assert numbers_not_in(svg_text(svg), facts) == []


# ---------- HTML ----------


def test_each_figure_goes_to_its_section():
    placed = place_figures(letter_json()["blocks"], figures(V, ALLOCATION), CONFIG["headings"])
    with_figure = [(i, b) for i, b in enumerate(placed) if "figure" in b]
    assert [b["type"] for _, b in with_figure] == ["paragraph", "table"]
    first, _ = with_figure[0]
    assert placed[first - 1] == {"type": "heading", "text": CONFIG["headings"]["month"]}


def test_the_page_shows_every_piece_of_the_letter():
    letter = letter_json()
    page = html.unescape(letter_html(letter, ALLOCATION, CONFIG["headings"]))
    for piece in printed_pieces(letter["blocks"]):
        assert piece in page


def test_the_letter_text_is_escaped():
    answer = {**good_letter(), "closing": "Fico à disposição <script>x</script> & até breve."}
    page = letter_html(letter_json(answer), ALLOCATION, CONFIG["headings"])
    assert "<script>" not in page and "&lt;script&gt;" in page


# ---------- checks on the printed text ----------


# What a PDF reader would extract from a good print: every piece, one per line.
PRINTED = "\n".join(printed_pieces(letter_json()["blocks"]))


def failed_checks(pages: int, text: str) -> list[str]:
    return [c.name for c in render_checks(pages, text, letter_json()) if not c.passed]


def test_the_checks_pass_when_the_pdf_has_everything():
    assert failed_checks(2, PRINTED) == []


def test_a_third_page_fails():
    assert failed_checks(3, PRINTED) == ["at most 2 pages"]


def test_a_part_cut_by_the_layout_fails():
    cut = PRINTED.replace(CONFIG["legal_notice"].split()[0], "")  # first word of the legal notice gone
    assert failed_checks(2, cut) == ["every part of the checked letter is in the PDF"]


def test_a_number_nobody_checked_fails():
    assert failed_checks(2, PRINTED + " 99,99%") == [
        "every number in the PDF is in the checked letter or its fact sheet"
    ]


# ---------- printing (Chromium) ----------


def print_or_skip(out_dir: Path, letter: dict) -> Path:
    (out_dir / "letter.json").write_text(json.dumps(letter, ensure_ascii=False), encoding="utf-8")
    (out_dir / "recommendations.json").write_text(json.dumps(PLAN, ensure_ascii=False), encoding="utf-8")
    try:
        return build_pdf(out_dir)
    except PlaywrightError as error:
        pytest.skip(f"Chromium for Playwright is not installed: {str(error)[:80]}")


def test_the_letter_prints_in_two_pages_and_passes(tmp_path):
    render = json.loads(print_or_skip(tmp_path, letter_json()).read_text(encoding="utf-8"))
    assert render["pages"] <= 2 and render["checks"]["failed"] == 0
    assert (tmp_path / "letter.pdf").exists() and (tmp_path / "letter.html").exists()


def test_a_letter_too_long_for_two_pages_is_rejected(tmp_path):
    long_letter = letter_json({**good_letter(), "closing": " ".join([good_letter()["month"]] * 16)})
    with pytest.raises(RenderRejected) as rejected:
        print_or_skip(tmp_path, long_letter)
    assert [c.name for c in rejected.value.failures] == ["at most 2 pages"]
    assert not (tmp_path / "letter.pdf").exists()
    assert (tmp_path / "letter_rejected.pdf").exists() and (tmp_path / "render_rejected.json").exists()
