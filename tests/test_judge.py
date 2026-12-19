"""Step 8 (letter.json -> judge.json), with the LLM replaced by canned answers."""

import json

import pytest
import yaml

from src.judge import judge as step
from src.judge.judge_checks import check_answer
from src.judge.judge_schema import CRITERIA, Review
from src.llm import checked_call, rivet

BLOCKS = [
    {"type": "title", "text": "Carta mensal de investimentos"},
    {"type": "greeting", "text": "Olá, Albert,"},
    {"type": "heading", "text": "Como foi o mês"},
    {"type": "paragraph", "text": "No mês, seus investimentos renderam +3,02%, acima do CDI, a taxa de referência."},
    {"type": "heading", "text": "Ajustes que vale considerar"},
    {"type": "paragraph", "text": "Vale considerar aplicar parte do saldo em Tesouro IPCA+ 2029, contra a inflação."},
    {"type": "legal", "text": "Esta carta tem caráter informativo."},
]
TEXT = step.letter_for_judge(BLOCKS)


def answer(**changes: dict) -> dict:
    """A review that passes every check; each test changes one criterion."""
    good = {
        "evidence": "seus investimentos renderam +3,02%, acima do CDI",
        "critique": "O texto é claro e explica o termo.",
        "verdict": "pass",
    }
    return {name: {**good, **changes.get(name, {})} for name in CRITERIA}


def failed(review: dict) -> list[str]:
    return [c.name for c in check_answer(review, TEXT)[1] if not c.passed]


def test_the_judge_reads_only_headings_and_paragraphs():
    assert "Albert" not in TEXT and "caráter informativo" not in TEXT
    assert TEXT.startswith("Como foi o mês\n\nNo mês")


def test_the_schema_has_one_field_per_criterion_and_a_closed_verdict():
    assert list(Review.model_fields) == list(CRITERIA)
    verdict = Review.model_json_schema()["$defs"]["Verdict"]
    assert verdict["properties"]["verdict"]["enum"] == ["pass", "fail"]
    # the passage and the critique come before the verdict: the model writes why before it decides
    assert list(verdict["properties"]) == ["evidence", "critique", "verdict"]


def test_an_answer_that_follows_every_rule_passes():
    assert failed(answer()) == []


@pytest.mark.parametrize(
    ("change", "check"),
    [
        (
            {"evidence": "seus investimentos renderam muito mais que o CDI"},
            "every passage is in the letter, word for word",
        ),
        ({"evidence": "acima do CDI"}, "every passage has at least 5 words"),
        ({"critique": "  "}, "every criterion has a critique"),
        ({"critique": "palavra " * 61}, "every critique has at most 60 words"),
        ({"critique": "The letter is clear and explains the term."}, "every critique is in Portuguese"),
    ],
)
def test_each_rule_is_checked(change: dict, check: str):
    assert failed(answer(tone=change)) == [check]


def test_a_verdict_out_of_the_list_fails_the_schema():
    assert failed(answer(clarity={"verdict": "maybe"})) == ["answer fits the schema"]


def test_the_summary_gives_each_verdict_and_what_failed():
    review = Review.model_validate(answer(clarity={"verdict": "fail"}))
    result = step.summary(review)
    assert result["failed"] == ["clarity"]
    assert result["verdicts"]["clarity"]["label"] == CRITERIA["clarity"]
    assert result["verdicts"]["tone"]["verdict"] == "pass"


def test_build_judgement_writes_judge_json(tmp_path, monkeypatch):
    (tmp_path / "letter.json").write_text(
        json.dumps({"reference_date": "2025-05-07", "blocks": BLOCKS}, ensure_ascii=False), encoding="utf-8"
    )
    fake = lambda graph, inputs, project_file: {"review": answer(), "usage": {"total_tokens": 10}}  # noqa: E731
    monkeypatch.setattr(checked_call.rivet, "run_graph", fake)
    result = json.loads(step.build_judgement(tmp_path).read_text(encoding="utf-8"))
    assert result["failed"] == [] and result["checks"]["failed"] == 0


def test_an_answer_that_fails_twice_leaves_no_score(tmp_path, monkeypatch):
    (tmp_path / "judge.json").write_text("{}", encoding="utf-8")  # an older score must not stay
    (tmp_path / "letter.json").write_text(
        json.dumps({"reference_date": "2025-05-07", "blocks": BLOCKS}, ensure_ascii=False), encoding="utf-8"
    )
    bad = answer(explains_why={"evidence": "uma frase que a carta não tem em lugar nenhum"})
    monkeypatch.setattr(checked_call.rivet, "run_graph", lambda graph, inputs, project_file: {"review": bad})
    with pytest.raises(step.JudgeRejected):
        step.build_judgement(tmp_path)
    assert not (tmp_path / "judge.json").exists() and (tmp_path / "judge_rejected.json").exists()


def test_the_graph_takes_the_letter_and_gives_the_review():
    graph = yaml.safe_load(rivet.PROJECT_FILE.read_text(encoding="utf-8"))["data"]["graphs"][step.GRAPH]
    nodes = graph["nodes"].values()
    inputs = {n["data"]["id"] for name, n in graph["nodes"].items() if "]:graphInput " in name}
    outputs = {n["data"]["id"] for name, n in graph["nodes"].items() if "]:graphOutput " in name}
    chat = next(n["data"] for name, n in graph["nodes"].items() if "]:chat " in name)
    assert inputs == {"letter", "response_schema", "feedback"} and outputs == {"review", "usage"}
    assert (chat["model"], chat["temperature"], chat["responseFormat"]) == ("gpt-4.1", 0, "json_schema")
    assert len(list(nodes)) == 9
