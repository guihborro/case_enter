"""Step 9 (every step's file -> revisao.html), on Albert's test data with a canned letter."""

import json

import pytest
import yaml

from src.advisor import sheet
from src.decisions import parse_decisions
from src.letter import letter as letter_step
from src.llm import rivet
from tests.test_letter import CANDIDATES, MACRO, METRICS, PLAN, PORTFOLIO, good_letter

COMMAND = "python run.py --client albert --date 2025-05-07"


@pytest.fixture
def out_dir(tmp_path, monkeypatch):
    """A client folder as run.py leaves it: the real letter step with a canned LLM answer, and a PDF record."""
    for name, data in (
        ("portfolio.json", {**PORTFOLIO, "checks": {"passed": 50}}),
        ("metrics.json", METRICS),
        ("candidates.json", CANDIDATES),
        ("recommendations.json", PLAN),
        ("render.json", {"pages": 2, "left_out_to_fit": ["contributions"], "checks": {"passed": 3}}),
    ):
        (tmp_path / name).write_text(json.dumps(data, ensure_ascii=False, default=str), encoding="utf-8")
    monkeypatch.setattr(rivet, "run_graph", lambda graph, inputs, project_file=None: {"letter": good_letter()})
    letter_step.build_letter(tmp_path, MACRO, confirmed=("matured_bond",))
    return tmp_path


def letter(out_dir) -> dict:
    return json.loads((out_dir / "letter.json").read_text(encoding="utf-8"))


def test_the_status_says_what_is_left_to_confirm(out_dir):
    pending = sheet.status(letter(out_dir), None, {"pages": 2})
    assert not pending["ready"] and pending["label"] == "Confirme 3 ponto(s) antes de enviar"
    done = {**letter(out_dir), "alerts": {"to_confirm": [], "confirmed": []}}
    judge = {"lowest": 3, "average": 4.6, "to_read": ["clarity"], "scores": {"clarity": {"label": "Clareza"}}}
    ready = sheet.status(done, judge, {"pages": 2})
    assert ready["ready"] and ready["label"] == "Pronta para enviar"
    assert ready["judge"] == {"lowest": 3, "average": "4,6"} and ready["to_read"] == ["Clareza"]


def test_each_suggestion_has_its_reasons_and_the_other_allowed_choices(out_dir):
    rows = {r["asset"].split(" (")[0]: r for r in sheet.suggestion_rows(PLAN, CANDIDATES, letter(out_dir)["facts"])}
    riza = next(r for name, r in rows.items() if name.startswith("Riza"))
    assert riza["action"] == "Reduzir" and riza["alternatives"] == ["nenhuma: o perfil pede esta redução"]
    assert "crédito privado acima do teto do perfil" in riza["why"]
    ipca = rows["Tesouro IPCA+ 2029"]
    assert ipca["asset"].endswith("(IPCA + 7,47% ao ano)")  # the rate from the fact sheet
    assert any("CDB de banco grande" in a for a in ipca["alternatives"])  # same class, not chosen


def test_the_decisions_template_is_a_valid_advisor_file(out_dir):
    text = sheet.decisions_template(letter(out_dir), CANDIDATES, PLAN, COMMAND)
    decisions = parse_decisions(yaml.safe_load(text))
    assert decisions.confirmed == ("matured_bond",) and decisions.remove == () and decisions.note == ""
    assert COMMAND in text and "C1 (Riza Lotus Plus" in text


def test_the_sheet_is_written_with_every_part(out_dir, tmp_path):
    page = sheet.build_sheet(out_dir, tmp_path / "monthly", COMMAND).read_text(encoding="utf-8")
    for part in (
        "Confirme 3 ponto(s) antes de enviar",
        "<code>large_monthly_move</code>",
        "Já conferidos por você: <code>matured_bond</code>",
        "O que a carta sugere, e por quê",
        "Para conversar com o cliente",
        "De onde vem cada número da carta",
        "CNPJ 43.917.493/0001-31",  # a source from the fact sheet
        "saíram os gráficos: de onde veio o resultado",
        f"Texto da carta: {letter(out_dir)['checks']['passed']} conferências",
        "Extrato em tabela: 50 conferências",
    ):
        assert part in page, part
    assert "Revisor automático (um segundo LLM" not in page  # no judge.json, no judge section
