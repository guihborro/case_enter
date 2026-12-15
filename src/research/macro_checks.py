"""Checks on the macro view the LLM read from the research report.

The LLM reads; the code makes sure that what it read is in the report. The view
is trusted only if every check passes:
  - the answer fits the schema, so each direction is one of its theme's directions;
  - the report date is the date of the report file;
  - each of the six themes appears exactly once;
  - each evidence quote is written in the report, word for word, with at least 6 words
    (the side-column lines that the PDF text mixes into sentences may be left out);
  - each number in a summary is written in the report.

What code cannot check is whether a quote really supports its direction. That
is measured against the golden file (scripts/eval_macro_view.py), and the quote
is kept next to each theme so the advisor can read it.
"""

from pydantic import ValidationError

from src.qa.check import Check
from src.qa.numbers import numbers_in_text, numbers_not_in
from src.qa.text import normalize
from src.research.macro_schema import DIRECTIONS, MacroView

MIN_EVIDENCE_WORDS = 6
SIDE_LINE_MAX_WORDS = 3


def without_side_lines(text: str) -> str:
    """The report text without the short stand-alone lines that the PDF extraction
    puts in the middle of sentences: the side column's names and job titles
    ("Rodolfo Margato", "Economista", "Contato"), bullets, chart labels and page numbers.

    In this text a line of the main column is long; a stand-alone line (blank line
    before and after) of at most 3 words is layout, not part of the sentence around it.
    """
    lines = text.split("\n")
    kept = []
    for i, line in enumerate(lines):
        alone = (i == 0 or not lines[i - 1].strip()) and (i == len(lines) - 1 or not lines[i + 1].strip())
        if not (alone and len(line.split()) <= SIDE_LINE_MAX_WORDS):
            kept.append(line)
    return "\n".join(kept)


def _quote_in_report(quote: str, report_versions: tuple[str, ...]) -> bool:
    """Is the quote in the report text, as is or with the side-column lines left out?"""
    quote = normalize(quote).strip(" \"'.,;:")
    return any(quote in version for version in report_versions)


def _short(text: str, size: int = 90) -> str:
    """A long quote cut for a check's detail."""
    return text if len(text) <= size else text[:size] + "..."


def schema_check(answer: dict) -> tuple[MacroView | None, Check]:
    """Parse the answer; a schema error becomes a failed check the model can read."""
    try:
        return MacroView.model_validate(answer), Check("answer fits the schema", True, "")
    except ValidationError as error:
        problems = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in error.errors())
        return None, Check("answer fits the schema", False, problems)


def view_checks(view: MacroView, report_text: str, report_date: str) -> list[Check]:
    """The report date, the six themes once each, and per theme its quote and numbers."""
    report = (normalize(report_text), normalize(without_side_lines(report_text)))
    report_numbers = numbers_in_text(report_text)
    themes = [t.theme for t in view.themes]
    missing = [t for t in DIRECTIONS if t not in themes]
    repeated = sorted({t for t in themes if themes.count(t) > 1})

    checks = [
        Check(
            "report date is the date of the report file",
            view.report_date == report_date,
            f"{view.report_date} vs {report_date}",
        ),
        Check(
            "each theme appears exactly once",
            not missing and not repeated,
            f"missing: {missing or 'none'}; repeated: {repeated or 'none'}",
        ),
    ]
    for t in view.themes:
        words = len(t.evidence.split())
        missing_numbers = numbers_not_in(t.summary, report_numbers)
        checks += [
            Check(
                f"{t.theme}: evidence is written in the report",
                _quote_in_report(t.evidence, report),
                f'"{_short(t.evidence)}"',
            ),
            Check(
                f"{t.theme}: evidence has at least {MIN_EVIDENCE_WORDS} words",
                words >= MIN_EVIDENCE_WORDS,
                f"{words} words",
            ),
            Check(
                f"{t.theme}: numbers in the summary are written in the report",
                not missing_numbers,
                f"not in the report: {missing_numbers}" if missing_numbers else "",
            ),
        ]
    return checks


def run_all_checks(answer: dict, report_text: str, report_date: str) -> tuple[MacroView | None, list[Check]]:
    """Schema first; then every check on the view."""
    view, schema = schema_check(answer)
    if view is None:
        return None, [schema]
    return view, [schema] + view_checks(view, report_text, report_date)
