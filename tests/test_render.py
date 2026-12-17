"""Step 7 (letter.json -> letter.pdf): the charts, the HTML, the checks on the printed file.

The letter is the canned one of test_letter.py, composed by the real code. The
last two tests print with Chromium (no network); they are skipped if
Playwright's browser is not installed (python -m playwright install chromium).
"""

import email
import html
import json
import re
from dataclasses import asdict
from email import policy
from pathlib import Path

import pytest
from playwright.sync_api import Error as PlaywrightError

from src import format_br as br
from src.letter.compose import compose, plain_text
from src.letter.letter_schema import Letter
from src.qa.numbers import numbers_in_text, numbers_not_in
from src.render.charts import (
    FONT_SIZE,
    RED,
    allocation_chart,
    contribution_chart,
    money,
    month_returns_chart,
    percent,
)
from src.render.email_draft import build_email
from src.render.fonts import font_faces, text_width
from src.render.html import amounts_whole, contribution_rows, figures, letter_html, place_figures
from src.render.pdf import RenderRejected, build_pdf, fit_to_pages, printed_pieces, render_checks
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


def test_money_reads_a_fact_back():
    assert money("R$ 2.660,84") == 2660.84
    assert money("-R$ 3.023,04") == -3023.04


def test_contribution_chart_puts_the_largest_gain_on_top_and_losses_in_red():
    rows = [("MRFG3", "-R$ 3.023,04"), ("HAPV3", "R$ 2.660,84"), ("LREN3", "R$ 2.282,38")]
    svg = contribution_chart(rows)
    names = re.findall(r'x="0\.0"[^>]*>([^<]+)</text>', svg)
    assert names == ["HAPV3", "LREN3", "MRFG3"]
    assert f'fill="{RED}"' in svg and 'text-anchor="end" dominant-baseline="central">-R$ 3.023,04</text>' in svg
    assert contribution_chart(rows[:1]) is None


def test_contribution_rows_come_from_the_fact_sheet():
    rows = contribution_rows(letter_json()["facts"])
    assert ("HAPV3", V["pnl_HAPV3"]) in rows and len(rows) >= 2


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
    contributions = contribution_chart(contribution_rows(letter_json()["facts"]))
    for svg in (month_returns_chart(V), allocation_chart(V, ALLOCATION), contributions):
        assert numbers_not_in(svg_text(svg), facts) == []


def label_spans(svg: str) -> list[tuple[str, float, float]]:
    """(label, left, right) of each text in the SVG, measured in the page's font."""
    spans = []
    for x, weight, anchor, label in re.findall(
        r'<text x="([\d.\-]+)"[^>]*font-weight="(\d+)" text-anchor="(\w+)"[^>]*>([^<]+)</text>', svg
    ):
        width = text_width(html.unescape(label), FONT_SIZE, bold=int(weight) > 500)
        left = float(x) - (width if anchor == "end" else 0)
        spans.append((label, left, left + width))
    return spans


def test_every_chart_label_fits_inside_its_chart():
    wide = {**V, "ibovespa": "+16,22%", "month_return": "-12,34%"}  # longer labels than Albert's
    contributions = contribution_chart(contribution_rows(letter_json()["facts"]))
    for svg in (month_returns_chart(V), month_returns_chart(wide), allocation_chart(V, ALLOCATION), contributions):
        width = float(re.search(r'width="([\d.]+)"', svg).group(1))
        outside = [label for label, left, right in label_spans(svg) if left < 0 or right > width]
        assert outside == []


def test_the_font_is_inside_the_page_and_bold_is_wider():
    assert font_faces().count("@font-face") == 2 and "base64," in font_faces()
    assert text_width("+6,22%", 10.5, bold=True) > text_width("+6,22%", 10.5) > 30


# ---------- HTML ----------


def test_each_figure_goes_to_its_section():
    letter = letter_json()
    placed = place_figures(letter["blocks"], figures(letter["facts"], ALLOCATION), CONFIG["headings"])
    side = [i for i, b in enumerate(placed) if b.get("side_figures")]
    wide = [b["type"] for b in placed if b.get("wide_figures")]
    assert len(side) == 1 and wide == ["paragraph", "table"]
    assert placed[side[0] - 1] == {"type": "heading", "text": CONFIG["headings"]["month"]}
    assert placed[side[0]]["wide_figures"][0]["caption"].startswith("De onde veio o resultado")


def test_the_page_shows_every_piece_of_the_letter():
    letter = letter_json()
    page = html.unescape(letter_html(letter, ALLOCATION, CONFIG["headings"])).replace("\u00a0", " ")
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


@pytest.mark.parametrize(
    ("pages_by_left_out", "expected"),
    [
        ({0: 2}, []),  # fits: every chart stays
        ({0: 3, 1: 2}, ["contributions"]),  # the largest chart goes first
        ({0: 3, 1: 3, 2: 2}, ["contributions", "allocation"]),
        ({0: 3, 1: 3, 2: 3, 3: 3}, ["contributions", "allocation", "month_returns"]),  # still too long
    ],
)
def test_charts_are_left_out_one_at_a_time_until_the_letter_fits(pages_by_left_out, expected):
    printed = []

    def print_with(leave_out: frozenset[str]) -> int:
        printed.append(leave_out)
        return pages_by_left_out[len(leave_out)]

    assert fit_to_pages(print_with) == expected
    assert printed[-1] == frozenset(expected)  # the file left on disk is the last one printed


def test_a_chart_left_out_is_not_on_the_page():
    page = letter_html(letter_json(), ALLOCATION, CONFIG["headings"], leave_out={"contributions"})
    assert "De onde veio o resultado" not in page and "Rendimento de" in page


def test_an_amount_never_breaks_after_the_currency_sign():
    assert amounts_whole("um ganho de R$ 5.833,70") == "um ganho de R$\u00a05.833,70"
    assert "R$\u00a0" in letter_html(letter_json(), ALLOCATION, CONFIG["headings"])


# ---------- email ----------


def test_the_email_carries_the_checked_pdf_and_no_number(tmp_path: Path):
    letter = {**letter_json(), "reference_date": str(REFERENCE)}
    (tmp_path / "letter.json").write_text(json.dumps(letter, ensure_ascii=False), encoding="utf-8")
    (tmp_path / "metrics.json").write_text(json.dumps({"window": METRICS["window"]}), encoding="utf-8")
    (tmp_path / "letter.pdf").write_bytes(b"%PDF-1.7 the checked letter")

    message = email.message_from_bytes(build_email(tmp_path).read_bytes(), policy=policy.default)
    assert message["Subject"] == "Sua carta mensal de investimentos: maio de 2025"
    assert message["To"] is None and message["X-Unsent"] == "1"  # the advisor adds the client and sends
    body = message.get_body(("plain",)).get_content()
    assert body.startswith(f"Olá, {CTX.client_first_name},") and CTX.advisor_name in body
    assert "de 07/04/2025 a 07/05/2025" in body and "R$" not in body and "%" not in body
    (attachment,) = message.iter_attachments()
    assert attachment.get_filename() == "carta_mensal_2025-05.pdf"
    assert attachment.get_content() == b"%PDF-1.7 the checked letter"
