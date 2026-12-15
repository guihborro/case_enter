"""Step 3 (research report -> macro_view.json), with the LLM replaced by canned answers."""

import copy
import json
from datetime import date
from pathlib import Path

import pytest

from src.llm import rivet
from src.research import macro_view as step
from src.research.macro_checks import run_all_checks

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = json.loads((ROOT / "tests" / "fixtures" / "macro_view_2025-02-06.json").read_text(encoding="utf-8"))
REPORT = (ROOT / "data" / "research" / "xp_macro_2025-02-06.txt").read_text(encoding="utf-8")
LETTER_DATE = date(2025, 5, 7)


def golden_with(theme: str, **changes) -> dict:
    answer = copy.deepcopy(GOLDEN)
    for entry in answer["themes"]:
        if entry["theme"] == theme:
            entry.update(changes)
    return answer


def failed(answer: dict, report_date: str = "2025-02-06") -> list[str]:
    _, checks = run_all_checks(answer, REPORT, report_date)
    return [c.name for c in checks if not c.passed]


# ---------- checks ----------

def test_golden_view_passes_every_check():
    assert failed(GOLDEN) == []


def test_quote_with_other_spacing_or_case_still_counts():
    quote = "  NO BRASIL, a economia   mostra sinais mais\nclaros de desaceleração.  "
    assert failed(golden_with("activity", evidence=quote)) == []


def test_quote_may_leave_out_the_side_column_that_cuts_the_sentence():
    # In the text: "Projetamos avanço de 2,0% para\n\nRodolfo Margato\n\no PIB de 2025, ..."
    quote = "Projetamos avanço de 2,0% para o PIB de 2025, após aumento de 3,6% em 2024."
    assert failed(golden_with("activity", evidence=quote)) == []


def test_quote_may_not_leave_out_words_of_the_main_text():
    quote = "Projetamos avanço de 2,0% para o PIB, após aumento de 3,6% em 2024."  # "de 2025" left out
    assert failed(golden_with("activity", evidence=quote)) == ["activity: evidence is written in the report"]


def test_paraphrased_quote_is_caught():
    quote = "No Brasil, a economia mostra sinais claros de desaceleração."  # "mais" left out
    assert failed(golden_with("activity", evidence=quote)) == ["activity: evidence is written in the report"]


def test_too_short_quote_is_caught():
    assert failed(golden_with("selic", evidence="taxa Selic terminal")) == ["selic: evidence has at least 6 words"]


def test_number_not_in_the_report_is_caught():
    summary = "Selic expected to reach a terminal rate of 16.25%."
    assert failed(golden_with("selic", summary=summary)) == [
        "selic: numbers in the summary are written in the report"]


def test_direction_of_another_theme_fails_the_schema():
    assert failed(golden_with("inflation", direction="rising")) == ["answer fits the schema"]


def test_missing_or_repeated_theme_is_caught():
    answer = copy.deepcopy(GOLDEN)
    answer["themes"][5] = copy.deepcopy(answer["themes"][0])  # fiscal_risk replaced by a second selic
    assert failed(answer) == ["each theme appears exactly once"]


def test_report_date_must_be_the_file_date():
    assert failed(GOLDEN, report_date="2025-03-06") == ["report date is the date of the report file"]


# ---------- which report ----------

def test_latest_report_published_on_or_before_the_letter(tmp_path):
    for day in ("2025-02-06", "2025-04-03", "2025-05-08"):
        (tmp_path / f"xp_macro_{day}.txt").write_text("report", encoding="utf-8")
    path, published = step.latest_report(LETTER_DATE, tmp_path)
    assert published == date(2025, 4, 3)  # the one of 8 May was not public on 7 May
    assert path.name == "xp_macro_2025-04-03.txt"


def test_no_report_before_the_letter_is_an_error(tmp_path):
    (tmp_path / "xp_macro_2025-05-08.txt").write_text("report", encoding="utf-8")
    with pytest.raises(FileNotFoundError):
        step.latest_report(LETTER_DATE, tmp_path)


# ---------- flow ----------

@pytest.fixture
def fake_llm(monkeypatch):
    """Replace the Rivet call; answers are returned in order and calls are recorded."""
    calls = []

    def install(*answers):
        def run_graph(graph, inputs, project_file=None):
            calls.append(inputs)
            return {"macro_view": answers[len(calls) - 1], "usage": {"total_tokens": 1}}
        monkeypatch.setattr(rivet, "run_graph", run_graph)
        return calls

    return install


def test_second_attempt_gets_the_failed_checks_and_can_fix_them(fake_llm, tmp_path):
    bad = golden_with("activity", evidence="A economia brasileira está desacelerando de forma clara.")
    calls = fake_llm(bad, GOLDEN)
    out = step.build_macro_view(LETTER_DATE, tmp_path)

    assert calls[0]["feedback"] == ""
    assert "activity: evidence is written in the report" in calls[1]["feedback"]
    assert "desacelerando de forma clara" in calls[1]["feedback"]  # the model sees its previous answer
    assert json.loads(out.read_text(encoding="utf-8")) == GOLDEN
    record = json.loads((tmp_path / "macro_view_extraction.json").read_text(encoding="utf-8"))
    assert [a["attempt"] for a in record["attempts"]] == [1, 2]


def test_run_stops_after_two_failed_attempts_and_keeps_no_view(fake_llm, tmp_path):
    (tmp_path / "macro_view.json").write_text("{}", encoding="utf-8")  # an older view
    bad = golden_with("selic", direction="above_target")
    fake_llm(bad, bad)
    with pytest.raises(step.MacroViewRejected):
        step.build_macro_view(LETTER_DATE, tmp_path)
    assert (tmp_path / "macro_view_rejected.json").exists()
    assert not (tmp_path / "macro_view.json").exists()


def test_cached_answer_is_reused_without_calling_the_llm(fake_llm, tmp_path):
    calls = fake_llm(GOLDEN)
    step.build_macro_view(LETTER_DATE, tmp_path)
    step.build_macro_view(LETTER_DATE, tmp_path)
    assert len(calls) == 1


def test_editing_another_graph_keeps_this_cache(tmp_path):
    project = tmp_path / "project.rivet-project"
    text = rivet.PROJECT_FILE.read_text(encoding="utf-8")
    project.write_text(text.replace("You extract data from the text", "You extract all data from the text"),
                       encoding="utf-8")
    assert rivet.graph_sha256("read_macro_view", project) == rivet.graph_sha256("read_macro_view")
    assert rivet.graph_sha256("extract_statement", project) != rivet.graph_sha256("extract_statement")
