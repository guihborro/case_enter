"""Copy what the case asks to see from the runs into deliverables/, which git keeps.

output/ is not versioned, so the letters a run writes would not reach someone
who only opens the repository. This script copies them to deliverables/ and
prints Albert's advisor sheet to PDF: the sheet's HTML links to the run's other
files, so a copy of the HTML alone would have broken links.

Run the pipeline first for each client, then:

    python scripts/collect_deliverables.py
"""

import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # run as a script from any folder

from playwright.sync_api import sync_playwright  # noqa: E402

from src.paths import ROOT, client_output_dir  # noqa: E402
from src.render.pdf import read_pdf  # noqa: E402

DELIVERABLES = ROOT / "deliverables"
MONTH = "2025-05"
DATE = "2025-05-07"
LETTERS = {  # client -> file name in deliverables/
    "albert": f"albert_letter_{DATE}.pdf",
    "beatriz": f"beatriz_letter_{DATE}_test_client.pdf",
}
SHEET = f"albert_advisor_sheet_{DATE}.pdf"


def print_page(html_file: Path, pdf_file: Path) -> None:
    """Print a page of the run, as the advisor sees it in the browser, to an A4 PDF."""
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page()
        page.goto(html_file.resolve().as_uri(), wait_until="load")
        margin = "12mm"
        page.pdf(
            path=str(pdf_file),
            format="A4",
            print_background=True,
            margin={"top": margin, "bottom": margin, "left": margin, "right": margin},
        )
        browser.close()


def main() -> None:
    """Copy each client's letter and print Albert's advisor sheet; stop if a run is missing."""
    DELIVERABLES.mkdir(exist_ok=True)
    for client, name in LETTERS.items():
        letter = client_output_dir(client, MONTH) / "letter.pdf"
        if not letter.exists():
            raise SystemExit(f"{letter} not found: run python run.py --client {client} --date {DATE} first")
        shutil.copyfile(letter, DELIVERABLES / name)
        print(f"{name}: {read_pdf(DELIVERABLES / name)[0]} pages")
    print_page(client_output_dir("albert", MONTH) / "revisao.html", DELIVERABLES / SHEET)
    print(f"{SHEET}: {read_pdf(DELIVERABLES / SHEET)[0]} pages")


if __name__ == "__main__":
    main()
