"""The checked letter (letter.json) as one self-contained HTML page, ready to print.

The template only lays out the blocks letter.json already holds, in their
order and with their exact text: what the client reads is what the checks
saw. Code adds the two charts (charts.py) where they help: the month's
returns beside the first paragraph of "Como foi o mês", the allocation
before and after the moves under the table of moves.
"""

from pathlib import Path

from jinja2 import Environment, FileSystemLoader
from markupsafe import Markup

from src.render.charts import allocation_chart, month_returns_chart

TEMPLATES = Path(__file__).parent / "templates"


def figures(facts: dict[str, str], allocation_after: dict | None) -> dict[str, dict]:
    """The charts, keyed by the letter section they illustrate (the keys of config/letter.yaml headings).

    Captions and notes are built from facts too, so they add no number of their own.
    """
    result = {}
    returns = month_returns_chart(facts)
    if returns:
        note = None
        if "month_coverage" in facts:
            note = f"Seus investimentos: só os que têm dado público, {facts['month_coverage']} do total investido."
        result["month"] = {
            "caption": f"Rendimento de {facts['month_start']} a {facts['reference_date']}",
            "svg": Markup(returns),  # built by code, every label escaped in charts.py
            "note": note,
            "attach_to": "paragraph",  # floats beside the section's first paragraph
        }
    allocation = allocation_chart(facts, allocation_after) if allocation_after else None
    if allocation:
        result["suggestions"] = {
            "caption": "Quanto do patrimônio está em cada classe: hoje e após os ajustes sugeridos",
            "svg": Markup(allocation),
            "note": None,
            "attach_to": "table",  # full width, under the table of moves
        }
    return result


def place_figures(blocks: list[dict], figures_by_section: dict[str, dict], headings: dict[str, str]) -> list[dict]:
    """Copy of the blocks where each figure is attached to its section's first block of the kind it asks for."""
    section_of_heading = {text: section for section, text in headings.items()}
    pending = dict(figures_by_section)
    placed, section = [], None
    for block in blocks:
        block = dict(block)
        if block["type"] == "heading":
            section = section_of_heading.get(block["text"])
        elif section in pending and block["type"] == pending[section]["attach_to"]:
            block["figure"] = pending.pop(section)
        placed.append(block)
    return placed


def letter_html(letter: dict, allocation_after: dict | None, headings: dict[str, str]) -> str:
    """The whole page: header (title and date), the blocks with their figures, the stylesheet inlined.

    Args:
        letter: letter.json, as written by step 6 after every check passed.
        allocation_after: recommendations.json's allocation_after (None without a plan).
        headings: config/letter.yaml headings, to find each section's first paragraph.
    """
    facts = {f["key"]: f["value"] for f in letter["facts"]}
    header = {b["type"]: b["text"] for b in letter["blocks"] if b["type"] in ("title", "date")}
    body = [b for b in letter["blocks"] if b["type"] not in ("title", "date")]
    env = Environment(loader=FileSystemLoader(TEMPLATES), autoescape=True)  # the letter's text is escaped
    return env.get_template("letter.html.j2").render(
        title=header["title"],
        date=header["date"],
        blocks=place_figures(body, figures(facts, allocation_after), headings),
        css=Markup((TEMPLATES / "letter.css").read_text(encoding="utf-8")),  # our own file, not data
    )
