"""The checked letter (letter.json) as one self-contained HTML page, ready to print.

The template only lays out the blocks letter.json already holds, in their
order and with their exact text: what the client reads is what the checks
saw. Code adds the three charts (charts.py) where they help, in "Como foi o
mês" the month's returns beside its paragraph and, under it, where the result
came from; in "Ajustes que vale considerar" the allocation before and after
the moves, under the table of moves. The charts are optional: the text never
refers to them, so pdf.py can leave one out when the letter would not fit.
"""

from collections.abc import Collection
from pathlib import Path

from jinja2 import Environment, FileSystemLoader
from markupsafe import Markup

from src.render.charts import allocation_chart, contribution_chart, month_returns_chart
from src.render.fonts import font_faces

TEMPLATES = Path(__file__).parent / "templates"


def _figure(name: str, caption: str, svg: str, attach_to: str, layout: str, note: str | None = None) -> dict:
    """One chart and where it goes: beside ("side", floated) or under ("wide") its section's first block of a kind."""
    # The SVG is built by code, every label escaped in charts.py.
    return {
        "name": name,
        "caption": caption,
        "svg": Markup(svg),
        "note": note,
        "attach_to": attach_to,
        "layout": layout,
    }


def contribution_rows(facts: list[dict]) -> list[tuple[str, str]]:
    """(asset name, amount) of each pnl_* fact; the label starts with the short name ("HAPV3: ganho no mês...")."""
    return [(f["label"].split(":")[0], f["value"]) for f in facts if f["key"].startswith("pnl_")]


def figures(facts: list[dict], allocation_after: dict | None, leave_out: Collection[str] = ()) -> dict[str, list[dict]]:
    """The charts, by the letter section they illustrate (the keys of config/letter.yaml headings).

    Captions and notes are built from facts too, so they add no number of their own.
    leave_out names charts to skip ("month_returns", "contributions", "allocation").
    """
    values = {f["key"]: f["value"] for f in facts}
    result = {}
    returns = month_returns_chart(values)
    if returns:
        note = None
        if "month_coverage" in values:
            note = f"Seus investimentos: só os que têm dado público, {values['month_coverage']} do total investido."
        caption = f"Rendimento de {values['month_start']} a {values['reference_date']}"
        result.setdefault("month", []).append(_figure("month_returns", caption, returns, "paragraph", "side", note))
    contributions = contribution_chart(contribution_rows(facts))
    if contributions:
        caption = "De onde veio o resultado do mês: quanto cada investimento ganhou ou perdeu, em reais"
        result.setdefault("month", []).append(_figure("contributions", caption, contributions, "paragraph", "wide"))
    allocation = allocation_chart(values, allocation_after) if allocation_after else None
    if allocation:
        caption = "Quanto do patrimônio está em cada classe: hoje e após os ajustes sugeridos"
        result.setdefault("suggestions", []).append(_figure("allocation", caption, allocation, "table", "wide"))
    return {section: [f for f in figs if f["name"] not in leave_out] for section, figs in result.items()}


def place_figures(
    blocks: list[dict], figures_by_section: dict[str, list[dict]], headings: dict[str, str]
) -> list[dict]:
    """Copy of the blocks where each figure is attached to its section's first block of the kind it asks for."""
    section_of_heading = {text: section for section, text in headings.items()}
    pending = {section: list(figs) for section, figs in figures_by_section.items()}
    placed, section = [], None
    for block in blocks:
        block = dict(block)
        if block["type"] == "heading":
            section = section_of_heading.get(block["text"])
        else:
            mine = [f for f in pending.get(section, []) if f["attach_to"] == block["type"]]
            if mine:
                block["side_figures"] = [f for f in mine if f["layout"] == "side"]
                block["wide_figures"] = [f for f in mine if f["layout"] == "wide"]
                pending[section] = [f for f in pending[section] if f not in mine]
        placed.append(block)
    return placed


def amounts_whole(text: str) -> str:
    """'R$ 5.833,70' never breaks between 'R$' and the number: a no-break space joins them on the page."""
    return text.replace("R$ ", "R$\u00a0")


def letter_html(
    letter: dict, allocation_after: dict | None, headings: dict[str, str], leave_out: Collection[str] = ()
) -> str:
    """The whole page: header (title and date), the blocks with their figures, the stylesheet inlined.

    Args:
        letter: letter.json, as written by step 6 after every check passed.
        allocation_after: recommendations.json's allocation_after (None without a plan).
        headings: config/letter.yaml headings, to find each section's first paragraph.
        leave_out: charts to skip so the letter fits (see pdf.fit_to_pages).
    """
    header = {b["type"]: b["text"] for b in letter["blocks"] if b["type"] in ("title", "date")}
    body = [b for b in letter["blocks"] if b["type"] not in ("title", "date")]
    env = Environment(loader=FileSystemLoader(TEMPLATES), autoescape=True)  # the letter's text is escaped
    env.filters["amounts_whole"] = amounts_whole
    return env.get_template("letter.html.j2").render(
        title=header["title"],
        date=header["date"],
        blocks=place_figures(body, figures(letter["facts"], allocation_after, leave_out), headings),
        # Our own files, not data: the font inside the page, then the stylesheet.
        css=Markup(font_faces() + "\n" + (TEMPLATES / "letter.css").read_text(encoding="utf-8")),
    )
