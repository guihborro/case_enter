"""Step 7: print the letter to PDF with Chromium and check what came out.

Chromium (through Playwright) is the browser engine, so the PDF looks like
the HTML in any browser. The printed file is then read back and checked, as
the other steps are: a layout can cut a paragraph, push the letter to a third
page, or a chart could carry a number nobody checked.

Checks on the PDF:
  1. at most MAX_PAGES pages (the case asks for a letter of up to two pages);
  2. every block of the checked letter is in the PDF, word for word;
  3. every number in the PDF is in the checked letter or its fact sheet.
If one fails, the PDF is kept as letter_rejected.pdf, the failures go to
render_rejected.json, and the run stops.
"""

from pathlib import Path

from playwright.sync_api import sync_playwright
from pypdf import PdfReader

from src import config
from src.files import read_json
from src.qa.check import Check, ChecksFailed, failed, save_step_result
from src.qa.numbers import numbers_in_text, numbers_not_in
from src.qa.text import normalize
from src.render.html import letter_html

MAX_PAGES = 2


class RenderRejected(ChecksFailed):
    """The printed letter failed its checks (see ChecksFailed)."""

    step = "PDF"


def print_pdf(html: str, out_file: Path) -> None:
    """Print the HTML to an A4 PDF; the page size and margins come from the stylesheet (@page)."""
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page()
        page.set_content(html, wait_until="load")
        page.pdf(path=str(out_file), prefer_css_page_size=True, print_background=True)
        browser.close()


def read_pdf(pdf_file: Path) -> tuple[int, str]:
    """(number of pages, the text of every page) as a reader of the file would get it."""
    reader = PdfReader(pdf_file)
    return len(reader.pages), "\n".join(page.extract_text() or "" for page in reader.pages)


def _squeezed(text: str) -> str:
    """Normalized and without any whitespace: a line break in the PDF is not a change of words."""
    return "".join(normalize(text).split())


def printed_pieces(blocks: list[dict]) -> list[str]:
    """Each piece of text the PDF must show: a block's text, a signoff line, a table cell."""
    pieces = []
    for block in blocks:
        if block["type"] == "table":
            pieces += [cell for row in [block["header"], *block["rows"]] for cell in row]
        elif block["type"] == "signoff":
            pieces += block["lines"]
        else:
            pieces.append(block["text"])
    return [piece for piece in pieces if piece.strip()]


def render_checks(pages: int, pdf_text: str, letter: dict) -> list[Check]:
    """The three checks on the printed letter (see the module docstring)."""
    printed = _squeezed(pdf_text)
    missing = [piece[:60] for piece in printed_pieces(letter["blocks"]) if _squeezed(piece) not in printed]
    allowed = numbers_in_text(letter["text"]) | numbers_in_text(" ".join(f["value"] for f in letter["facts"]))
    unknown = numbers_not_in(pdf_text, allowed)
    return [
        Check(f"at most {MAX_PAGES} pages", pages <= MAX_PAGES, f"{pages} pages"),
        Check("every part of the checked letter is in the PDF", not missing, f"missing: {missing or 'none'}"),
        Check(
            "every number in the PDF is in the checked letter or its fact sheet",
            not unknown,
            f"unknown: {unknown or 'none'}",
        ),
    ]


def build_pdf(out_dir: Path) -> Path:
    """Read letter.json (and the plan for the allocation chart); write letter.html, letter.pdf and render.json.

    Returns:
        render.json, which records the pages and the checks.

    Raises:
        RenderRejected: a check failed; the PDF is kept as letter_rejected.pdf.
    """
    letter = read_json(out_dir / "letter.json")
    plan_file = out_dir / "recommendations.json"
    allocation_after = read_json(plan_file)["allocation_after"] if plan_file.exists() else None
    html = letter_html(letter, allocation_after, config.load_letter_config()["headings"])
    (out_dir / "letter.html").write_text(html, encoding="utf-8")

    pdf_file, rejected_pdf = out_dir / "letter.pdf", out_dir / "letter_rejected.pdf"
    print_pdf(html, pdf_file)
    pages, text = read_pdf(pdf_file)
    checks = render_checks(pages, text, letter)
    if failed(checks):
        pdf_file.replace(rejected_pdf)  # never leave a failed PDF where a good one is expected
    else:
        rejected_pdf.unlink(missing_ok=True)
    result = {
        "pdf": pdf_file.name,
        "pages": pages,
        "checks": {
            "passed": sum(c.passed for c in checks),
            "failed": len(failed(checks)),
            "details": [c.as_dict() for c in checks],
        },
    }
    return save_step_result(
        out_dir / "render.json", result, checks, {"pdf": rejected_pdf.name, "pages": pages}, RenderRejected
    )
