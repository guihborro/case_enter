"""Step 9 (every step's file -> revisao.html), on Albert's test data with a canned letter."""

import json

import pytest
import yaml

from src.advisor import sheet
from src.decisions import parse_decisions
from src.letter import letter as letter_step
from src.llm import rivet
from src.rules.candidates import apply_advisor
from tests.test_letter import CANDIDATES as RULES_RESULT
from tests.test_letter import MACRO, METRICS, PLAN, PORTFOLIO, good_letter

COMMAND = "python run.py --client albert --date 2025-05-07"
CANDIDATES = apply_advisor(RULES_RESULT)  # candidates.json as step 4 writes it, with the advisor's limits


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
    assert not pending["ready"] and pending["label"] == "Pendente: confirme 4 pontos antes do envio"
    done = {**letter(out_dir), "alerts": {"to_confirm": [], "confirmed": []}}
    judge = {
        "failed": ["clarity"],
        "verdicts": {"clarity": {"label": "Clareza", "verdict": "fail"}, "tone": {"label": "Tom", "verdict": "pass"}},
    }
    ready = sheet.status(done, judge, {"pages": 2})
    assert ready["ready"] and ready["label"] == "Pronta para envio"
    assert ready["judge"] == {"passed": 1, "total": 2} and ready["to_read"] == ["Clareza"]


def test_each_suggestion_says_why_and_what_the_advisor_may_decide(out_dir):
    rows = {r["asset"].split(" (")[0]: r for r in sheet.suggestion_rows(PLAN, CANDIDATES, letter(out_dir)["facts"])}
    riza = next(r for name, r in rows.items() if name.startswith("Riza"))
    assert riza["action"] == "Reduzir" and "crédito privado acima do teto do perfil" in riza["why"]
    assert riza["decision"] == {"required": "corrige um limite do perfil"}  # no choice
    brave = next(r for name, r in rows.items() if name.startswith("Brave"))
    assert brave["decision"] == {"keep": "Brave I FIC FIM CP"}  # a scenario reduction: the advisor may keep it
    ipca = rows["Tesouro IPCA+ 2029"]
    assert ipca["asset"].endswith("(IPCA + 7,47% ao ano)")  # the rate from the fact sheet
    assert ipca["decision"] == {"remove": ipca["id"]}  # other fixed income purchases remain
    ibiuna = next(r for name, r in rows.items() if name.startswith("Ibiuna"))
    assert ibiuna["decision"]["required"].startswith("única aplicação em multimercado")


def test_the_limits_are_written_for_the_advisor():
    notes = sheet.limit_notes(CANDIDATES)
    assert notes[0].startswith("Reduções que corrigem um limite do perfil ficam na carta: C")
    assert any(
        n.startswith("Renda fixa e crédito está abaixo da faixa do perfil: fica pelo menos uma de") for n in notes
    )
    assert any(n.startswith("Multimercado está abaixo da faixa do perfil: fica C") for n in notes)
    assert any(n.endswith("fica pelo menos uma aplicação.") for n in notes)  # idle money: no list of every id
    others = sheet.other_rows(PLAN, CANDIDATES)
    assert others and all(o["decision"].get("remove") for o in others)  # what the plan did not use


def test_the_decisions_text_is_a_valid_advisor_file(out_dir):
    text = sheet.decisions_template(letter(out_dir), COMMAND)
    decisions = parse_decisions(yaml.safe_load(text))
    assert decisions.confirmed == ("matured_bond",) and decisions.remove == () and decisions.note == ""
    assert COMMAND in text
    assert 'confirmed: ["matured_bond"]' in text  # the same line the page's script writes (JSON.stringify)


def test_the_sheet_is_written_with_every_part(out_dir, tmp_path):
    page = sheet.build_sheet(out_dir, tmp_path / "monthly", COMMAND).read_text(encoding="utf-8")
    for part in (
        "Pendente: confirme 4 pontos antes do envio",
        'data-confirm="large_monthly_move">',  # a box to tick, not ticked yet
        'data-confirm="matured_bond" checked>',  # confirmed in advisor.yaml
        "Variação grande no mês",
        "Sugestões da carta",
        "Obrigatória",
        "Limites do perfil para as suas decisões",
        "Para conversar com o cliente",
        "De onde vem cada número da carta",
        "CNPJ 43.917.493/0001-31",  # a source from the fact sheet
        "saíram os gráficos: de onde veio o resultado",
        f"texto da carta: {letter(out_dir)['checks']['passed']}",
        "extrato: 50",
        "Sem leitura automática para esta carta.",  # no judge.json
        'id="limit-groups"',
        "navigator.clipboard",  # the script is inside the page: the sheet is one file
    ):
        assert part in page, part


def test_what_the_plan_leaves_for_the_next_letters_is_on_the_sheet():
    row = {
        "limit": "private_credit",
        "assets": ["Riza Lotus Plus", "Brave I"],
        "limit_pct": 30,
        "share_after_pct": 37.93,
        "excess_after_brl": 30688.51,
        "more_letters": 1,
    }
    assert sheet.after_plan_rows({"limits_after_plan": [row]}) == [
        "Crédito privado (Riza Lotus Plus, Brave I): 37,93% do patrimônio depois deste plano, limite de 30%. "
        "Faltam R$ 30.688,51: cerca de 1 carta a mais no limite mensal, se não sobrar dinheiro parado."
    ]
    assert sheet.after_plan_rows({}) == []  # a plan made before this field existed
