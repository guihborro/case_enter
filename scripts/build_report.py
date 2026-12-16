"""Build docs/report.pdf, the case's short report, from docs/report.md.

The report is printed the same way as the letter (Chromium through
Playwright), and the build fails if it runs past two pages, the case's limit.

    python scripts/build_report.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # run as a script from any folder

import markdown  # noqa: E402

from src.paths import ROOT  # noqa: E402
from src.render.fonts import font_faces  # noqa: E402
from src.render.pdf import print_pdf, read_pdf  # noqa: E402

SOURCE = ROOT / "docs" / "report.md"
STYLE = ROOT / "docs" / "report.css"
OUTPUT = ROOT / "docs" / "report.pdf"
MAX_PAGES = 2


def report_html(text: str, css: str) -> str:
    """The Markdown as one HTML page with its stylesheet inlined (tables need the 'tables' extension)."""
    body = markdown.markdown(text, extensions=["tables"])
    return (
        '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">'
        f"<title>Monthly investment letter, v2: short report</title><style>{css}</style></head>"
        f"<body>{body}</body></html>"
    )


def main() -> None:
    """Print the report and check its length."""
    css = font_faces() + "\n" + STYLE.read_text(encoding="utf-8")  # the same font on any computer
    html = report_html(SOURCE.read_text(encoding="utf-8"), css)
    print_pdf(html, OUTPUT)
    pages, _ = read_pdf(OUTPUT)
    print(f"{OUTPUT.relative_to(ROOT)}: {pages} pages")
    if pages > MAX_PAGES:
        raise SystemExit(f"The report must fit in {MAX_PAGES} pages; shorten docs/report.md.")


if __name__ == "__main__":
    main()
