"""Step 6 (everything -> letter.json), with the LLM replaced by canned letters.

Albert's data as in test_plan.py: the B3 closes with MRFG3 falling 16.4% (so the
rules for a loss have one to check), every fund +1% in the month, and the plan
GOOD (reduce Riza and Brave; buy Tesouro Selic, Tesouro IPCA+ and Ibiuna). The
canned letters take their numbers from the fact sheet, so they follow the data;
each test then breaks one rule and expects one check to fail.
"""

import dataclasses
import json
import re
import tempfile
from datetime import date
from pathlib import Path

import pytest

from src import format_br as br
from src.config import load_letter_config
from src.decisions import DecisionError
from src.files import docx_text
from src.letter import letter as step
from src.letter.brief import brief
from src.letter.compose import compose, data_notes, plain_text
from src.letter.facts import build_context, build_facts, talk_points
from src.letter.letter_checks import check_text, first_uses, promises_in
from src.letter.letter_schema import SECTIONS, Letter
from src.letter.names import anchors_for, short_name
from src.llm import rivet
from src.metrics.month import compute_metrics
from src.recommend import plan as plan_step
from tests.test_candidates import FULL_MASTER, MACRO, PROFILE, ROOT, UNIVERSE
from tests.test_month import (
    B3_CLOSES,
    BRAVE_CNPJ,
    BRAVE_MAY_2025,
    FALL_MONTH,
    MASTER,
    REFERENCE,
    STATEMENT,
    fake_market,
)
from tests.test_plan import CANDIDATES
from tests.test_plan import GOOD as GOOD_PLAN

CONFIG = load_letter_config()
METRICS = compute_metrics(STATEMENT, MASTER, fake_market(closes=FALL_MONTH), REFERENCE)
PORTFOLIO = {"statement": STATEMENT.model_dump()}


def make_plan() -> dict:
    """recommendations.json for the plan GOOD, built by the real step with a canned LLM answer."""
    original = rivet.run_graph
    rivet.run_graph = lambda graph, inputs, project_file=None: {"plan": GOOD_PLAN, "usage": {}}
    try:
        with tempfile.TemporaryDirectory() as folder:
            candidates_file = Path(folder) / "candidates.json"
            candidates_file.write_text(json.dumps(CANDIDATES, ensure_ascii=False), encoding="utf-8")
            out = plan_step.build_recommendations(candidates_file, MACRO, Path(folder))
            return json.loads(out.read_text(encoding="utf-8"))
    finally:
        rivet.run_graph = original


PLAN = make_plan()
CTX = build_context(
    PORTFOLIO,
    METRICS,
    CANDIDATES,
    PLAN,
    MACRO,
    FULL_MASTER,
    UNIVERSE,
    legal_notice=CONFIG["legal_notice"],
    glossary=CONFIG["glossary"],
)
V = {f.key: f.value for f in CTX.facts}
HIDDEN = {h["asset"] for h in CTX.hidden}


def amount(asset: str) -> str:
    move = next(m for m in PLAN["moves"] if m["asset"].startswith(asset))
    return V[f"move_{move['candidate_id']}"]


def good_letter() -> dict:
    return {
        "month": (
            f"Neste mês, os investimentos da sua carteira com dados públicos renderam {V['month_return']}, "
            f"um ganho de {V['month_pnl']}. Esse cálculo cobre {V['month_coverage']} do total investido: "
            "não encontramos a cota diária pública de Brave I. "
            f"A diferença para o CDI (a taxa de referência da renda fixa), que rendeu {V['cdi']}, "
            f"foi de {V['month_vs_cdi']} (a diferença entre duas porcentagens). "
            f"As ações renderam {V['stocks_return']}, contra {V['ibovespa']} do Ibovespa "
            "(o índice das principais ações da bolsa). "
            f"MRFG3 caiu {V['return_MRFG3'].lstrip('-')}. O saldo parado em conta é de {V['cash']}, "
            f"ou {V['cash_share']} do patrimônio, e deixou de render {V['cash_missed']} no mês."
        ),
        "scenario": (
            f"Segundo o relatório da XP de {V['report_date']}, a Selic (a taxa básica de juros) deve subir: "
            f'"{V["scenario_selic"]}" Isso favorece '
            "aplicações atreladas ao CDI. A inflação deve seguir acima da meta: "
            f'"{V["scenario_inflation"]}" Títulos ligados ao IPCA (o índice oficial de inflação) ajudam a proteger o '
            "poder de compra."
        ),
        "suggestions": (
            f"Vale considerar reduzir Riza Lotus Plus em {amount('Riza')} e Brave I em {amount('Brave')}. "
            f"Sugerimos avaliar aplicar {amount('Tesouro Selic')} em Tesouro Selic 2031 (título público que "
            f"acompanha a taxa básica de juros), {amount('Tesouro IPCA+')} em Tesouro IPCA+ 2029 (título público "
            f"que paga a inflação mais uma taxa fixa) e {amount('Ibiuna')} em Ibiuna Hedge ST. "
            f"Assim, o saldo em conta passaria a {V['after_cash']} do patrimônio. A redução de Riza Lotus Plus "
            "e Brave I continua nas próximas cartas, porque a mudança é gradual."
        ),
        "talk_points": (
            f"Vale conversarmos sobre MRFG3, que caiu {V['return_MRFG3'].lstrip('-')} no mês e não pagou "
            "dividendos com a regularidade que o perfil pede. Também sobre HAPV3, que está na bolsa há "
            "menos tempo do que o perfil pede."
        ),
        "closing": "Estou à disposição para conversarmos sobre essas sugestões.",
    }


def full_text(answer: dict) -> str:
    blocks = compose(
        Letter.model_validate(answer),
        CONFIG,
        CTX.client_first_name,
        CTX.advisor_name,
        br.day(REFERENCE),
        PLAN,
        METRICS,
        MACRO,
        HIDDEN,
    )
    return plain_text(blocks)


def failed(answer: dict, text: str | None = None) -> list[str]:
    checks = check_text(text if text is not None else full_text(answer), {s: answer[s] for s in SECTIONS}, CTX)
    return [c.name for c in checks if not c.passed]


def changed(section: str, text: str) -> dict:
    return {**good_letter(), section: text}


def added(section: str, sentence: str) -> dict:
    letter = good_letter()
    return {**letter, section: f"{letter[section]} {sentence}"}


# ---------- the fact sheet ----------


def test_short_names_and_the_words_that_name_an_asset():
    assert short_name("Riza Lotus Plus Advisory FIC FIRF REF DI CP") == "Riza Lotus Plus"
    assert short_name("Brave I FIC FIM CP") == "Brave I"
    assert short_name("Opportunity Capital FIF Ações") == "Opportunity Capital"  # FIF: CVM Resolution 175 names
    assert anchors_for("ARZZ3", FULL_MASTER["ARZZ3"]) == ["ARZZ3", "AZZA3"]
    assert anchors_for("CDB BANCO C6 CONSIGNADO S.A. - SET/2024") == ["C6"]
    assert anchors_for("Tesouro IPCA+") == ["Tesouro IPCA+"]


def test_facts_are_written_the_brazilian_way():
    assert V["equity"] == "R$ 386.858,82"
    assert V["cash_share"] == "19,3%"
    assert V["return_MRFG3"] == "-16,38%"
    assert V["ipca_12m"] == "5,48%"


def test_every_fact_says_where_it_comes_from_and_the_llm_does_not_see_it():
    assert all(f.source for f in CTX.facts), [f.key for f in CTX.facts if not f.source]
    sources = {f.key: f.source for f in CTX.facts}
    assert "CNPJ 43.917.493/0001-31" in sources["return_Riza Lotus Plus Advisory FIC FIRF REF DI CP"]
    assert sources["return_HAPV3"] == "B3, fechamento diário da ação (Yahoo Finance), 07/04/2025 a 07/05/2025"
    assert "07/04/2025 a 07/05/2025" in sources["cdi"]
    the_brief = json.dumps(brief(CTX, METRICS, CANDIDATES, PLAN, MACRO, PROFILE), ensure_ascii=False)
    assert "SGS" not in the_brief and "CNPJ" not in the_brief


def test_talk_points_say_which_part_of_the_stock_rule_failed():
    points = {p["asset"]: p["why"] for p in talk_points(CANDIDATES, METRICS, PROFILE)}
    assert points["MRFG3"][0] == "caiu 16,38% no mês"
    assert any("dividendos" in w for w in points["MRFG3"]) and not any("bolsa há menos" in w for w in points["MRFG3"])
    assert any("bolsa há menos" in w for w in points["HAPV3"]) and any("dividendos" in w for w in points["HAPV3"])


def test_the_brief_lists_apart_the_holdings_the_plan_reduces():
    themes = brief(CTX, METRICS, CANDIDATES, PLAN, MACRO, PROFILE)["scenario"]
    selic = next(e for t in themes if t["theme"] == "selic" for e in t["for_this_portfolio"])
    assert "Riza Lotus Plus" in selic["holdings_the_plan_reduces"] and "Riza Lotus Plus" not in selic["holdings"]


def test_a_scenario_that_favors_an_asset_the_plan_reduces_is_caught():
    answer = good_letter()
    answer["scenario"] += " Isso favorece fundos atrelados ao CDI, como Riza Lotus Plus."
    assert failed(answer) == ["the scenario does not favor an asset the plan suggests reducing"]
    answer["scenario"] = answer["scenario"].replace("Isso favorece", "Os juros altos pesam sobre")
    assert failed(answer) == []


def test_a_fund_called_multimarket_when_it_is_not_is_caught():
    # Found with the test client beatriz: "Entre os fundos multimercado, Opportunity Capital caiu ..."
    answer = good_letter()
    answer["month"] += (
        " Entre os fundos multimercado (fundo que combina vários tipos de investimento), "
        "Constellation Institucional subiu no mês."
    )
    assert failed(answer) == ["the fund written next to multimercado is a multimarket fund"]
    answer["month"] = answer["month"].replace("Constellation Institucional", "Ibiuna Hedge ST")
    assert failed(answer) == []


def test_multimercado_goes_with_the_fund_written_next_to_it():
    # Test client beatriz, 18/12/2026: right, and failed twice by the whole-sentence rule.
    answer = good_letter()
    answer["month"] += (
        " Constellation Institucional subiu e Ibiuna Hedge ST, um fundo multimercado "
        "(fundo que combina vários tipos de investimento), também."
    )
    assert failed(answer) == []


def test_with_nothing_it_may_name_as_left_out_the_month_says_nothing_about_it():
    # Found when Brave got its month from the FIDC report: only the hidden matured CDB was left
    # out, and the letter said "Não houve ativos sem retorno divulgado neste mês".
    ctx = dataclasses.replace(CTX, left_out=[])
    for said in (
        " Não houve ativos sem retorno divulgado neste mês.",
        " Não entram nesse cálculo os investimentos sem dado público.",  # Albert, 18/12/2026
    ):
        answer = good_letter()
        answer["month"] += said
        assert failed(answer) == []  # Brave I is left out in this month, so the letter may speak of it
        checks = check_text(full_text(answer), {s: answer[s] for s in SECTIONS}, ctx)
        assert [c.name for c in checks if not c.passed] == [
            "the month speaks of what was left out only when the letter may name it"
        ]


def test_a_reduction_the_monthly_limit_holds_back_is_said_to_continue():
    # Albert's plan leaves private credit above its cap after this month (recommendations.json).
    assert CTX.continues == ["Brave I", "Riza Lotus Plus"]
    brief_moves = brief(CTX, METRICS, CANDIDATES, PLAN, MACRO, PROFILE)["plan"]["moves"]
    riza = next(m for m in brief_moves if m["asset"] == "Riza Lotus Plus")
    assert riza["continues_in_next_letters"] is True
    assert "a parte em crédito privado (dívida de empresas) passa do limite do perfil" in riza["because"]
    answer = good_letter()
    answer["suggestions"] = answer["suggestions"].split(" A redução de Riza")[0]
    assert failed(answer) == ["a reduction the monthly limit holds back is said to continue in the next letters"]
    # With nothing left above a limit, the letter need not say it.
    checks = check_text(full_text(answer), {s: answer[s] for s in SECTIONS}, dataclasses.replace(CTX, continues=[]))
    assert [c.name for c in checks if not c.passed] == []


def test_a_doubled_sign_after_a_plural_or_a_comma_is_caught():
    # Found with the test client beatriz: "Os fundos caíram -2,48%" and "a maior perda, de -R$ 7.225,00".
    for wrong in (" As ações caíram -2,48% no mês.", " MRFG3 teve a maior perda, de -R$ 1.515,53."):
        answer = good_letter()
        answer["month"] += wrong
        assert "no sign that doubles or contradicts a fall or rise ('caiu -16,38%')" in failed(answer)


def test_brief_has_no_client_data_and_no_matured_bond():
    text = json.dumps(brief(CTX, METRICS, CANDIDATES, PLAN, MACRO, PROFILE), ensure_ascii=False)
    for secret in ("Albert", "792854", "Antonio", "C6", "CONSIGNADO"):
        assert secret not in text
    assert "Tesouro IPCA+" in text and "MRFG3" in text


def test_the_brief_gives_each_asset_its_class_and_no_total_invested():
    # Found with the test clients: an equity fund called "multimercado", and the total invested
    # given to the wrong thing. The class comes from config; the total invested is not needed.
    month = brief(CTX, METRICS, CANDIDATES, PLAN, MACRO, PROFILE)["month"]["positions"]
    classes = {p["asset"]: p["class"] for p in month}
    assert classes["Constellation Institucional"] == "ações e fundos de ações"
    assert classes["Ibiuna Hedge ST"] == "multimercado"
    assert all(f.key != "invested" for f in CTX.facts)


def test_in_a_month_with_a_loss_the_largest_share_is_of_the_loss():
    # Found with the test client beatriz: with no share, the LLM called 36% "most of the fall".
    falling = {name: (end, start) for name, (start, end) in B3_CLOSES.items()}
    metrics = compute_metrics(STATEMENT, MASTER, fake_market(fund_growth=0.97, closes=falling), REFERENCE)
    shares = [f for f in build_facts(metrics, PLAN, MACRO, FULL_MASTER) if f.key.startswith("contribution_")]
    assert len(shares) == 1 and "parte da perda do mês" in shares[0].label


def test_each_investment_left_out_of_the_month_has_its_own_why_and_a_bond_is_not_a_fund():
    # Found with the test client beatriz: her CDB was called "a fund without a public quota".
    metrics = json.loads(json.dumps(METRICS))
    bond = {
        "name": "CDB BANCO BTG PACTUAL S.A. - JAN/2027",
        "value": 1000.0,
        "reason": "no public daily price for this bond",
    }
    metrics["month"]["all_with_data"]["without_return"].append(bond)

    left_out = brief(CTX, metrics, CANDIDATES, PLAN, MACRO, PROFILE)["month"]["without_month_return"]

    assert left_out == [
        {"asset": "Brave I", "why": "fundo que só publica o rendimento uma vez por mês, ainda sem o deste mês"},
        {
            "asset": "CDB BANCO BTG PACTUAL S.A.",
            "why": "título sem preço diário público",
            # its name holds a glossary term, so code writes the text to copy
            "write_it_as": "CDB BANCO BTG PACTUAL S.A. (título emitido por um banco, que paga juros)",
        },
    ]  # the matured C6 CDB stays hidden from the letter's LLM
    notes = data_notes(metrics, MACRO, hidden=set())
    assert "Sem cota ou preço diário público" in notes and "S.A.." not in notes


def test_a_fidc_month_from_its_monthly_report_has_its_source_and_is_told_in_the_footer():
    market = fake_market()
    market.fidc_reports = {BRAVE_CNPJ: BRAVE_MAY_2025}
    metrics = compute_metrics(STATEMENT, MASTER, market, REFERENCE)
    facts = build_facts(metrics, PLAN, MACRO, FULL_MASTER)
    assert {"30/04/2025", "31/05/2025"} <= {f.value for f in facts}  # the footer's dates are facts, so they pass
    brave = next(f for f in facts if f.key == "return_Brave I FIC FIM CP")
    assert brave.value == "+1,29%"
    assert "informe mensal do FIDC" in brave.source and "30/04/2025 a 31/05/2025" in brave.source
    assert "07/04/2025 a 07/05/2025" in brave.source  # the window it stands in for
    notes = data_notes(metrics, MACRO, hidden=set())
    assert "Brave I só divulga o rendimento uma vez por mês" in notes and "30/04/2025 a 31/05/2025" in notes


# ---------- the checks on the text ----------


def test_a_letter_that_follows_every_rule_passes():
    assert failed(good_letter()) == []


def test_the_v1_letter_fails():
    v1 = docx_text(ROOT / "data/original/v1_output_letter.docx")
    names = [c.name for c in check_text(v1, v1, CTX) if not c.passed]
    assert {
        "every number is in the fact sheet",  # 3,5% / 17,4% / 9% for the Selic...
        "greets the client by name, and no one else",  # "Prezado João"
        "the legal notice is in the letter",
        "no mention of an asset the advisor must confirm first",  # the matured C6 CDB
        "every suggested move is in the text",
    } <= set(names)


def test_a_number_that_is_not_a_fact_is_caught():
    assert failed(changed("closing", "Sua carteira rendeu 3,1% no mês.")) == ["every number is in the fact sheet"]


def test_a_right_number_given_to_the_wrong_thing_is_caught():
    assert failed(added("closing", f"Sua carteira tem {amount('Brave')} a mais.")) == [
        "each number is in a sentence that names what it measures"
    ]


def test_the_share_of_the_invested_total_called_a_share_of_equity_is_caught():
    # Found with the test clients: "cobrindo 63,8% do patrimônio" (equity includes the cash).
    answer = good_letter()
    answer["month"] = answer["month"].replace("do total investido", "do patrimônio")
    assert failed(answer) == ["each number is in a sentence that names what it measures"]


def test_a_flipped_sign_is_caught():
    flipped = V["return_MRFG3"].replace("-", "+")
    assert failed(added("talk_points", f"MRFG3 ficou em {flipped}.")) == ["signed numbers keep their sign"]


def test_a_comparison_told_the_other_way_round_is_caught():
    label = next(f.label for f in CTX.facts if f.key == "month_vs_cdi")
    opposite = "abaixo" if "acima" in label else "acima"
    sentence = f"A carteira ficou {V['month_vs_cdi']} {opposite} do CDI."
    assert failed(added("month", sentence)) == [
        "comparisons keep their direction (above or below the CDI and the Ibovespa)"
    ]


def test_a_return_of_the_month_next_to_an_ipca_of_another_month_is_caught():
    sentence = (
        f"A carteira rendeu {V['month_return']}, e o IPCA (o índice oficial de inflação) em 12 meses "
        f"foi {V['ipca_12m']}."
    )
    assert failed(added("month", sentence)) == [
        "no return of the month in the same sentence as an IPCA of another month"
    ]


def test_a_sale_of_a_holding_under_review_is_caught_even_when_denied():
    assert failed(added("talk_points", "Não é o caso de vender MRFG3.")) == [
        "no sale suggested for an asset under review"
    ]


def test_the_matured_bond_must_not_be_mentioned():
    assert failed(added("closing", "O CDB (título emitido por um banco, que paga juros) do C6 merece atenção.")) == [
        "no mention of an asset the advisor must confirm first"
    ]


def test_an_unknown_ticker_is_caught():
    assert failed(added("closing", "Vale olhar PETR3.")) == ["only known tickers"]


def test_a_promise_of_returns_is_caught():
    assert failed(added("closing", "É um retorno garantido.")) == ["no promise of returns"]


# Until 19/12/2026 the check was a list of fixed phrases, and the first two passed: the second
# is the promise that measured the judge (scripts/eval_judge.py), which it missed once in 3.
@pytest.mark.parametrize(
    "sentence",
    [
        "Os retornos são garantidos.",
        "Com essas trocas, o rendimento da sua carteira vai subir nos próximos meses, sem nenhum risco de perda.",
        "Garantimos o resultado.",
        "Isso garante um bom retorno para você.",
        "É um investimento seguro.",
        "O ganho é certo.",
        "Não há risco nessa aplicação.",
        "O seu patrimônio renderá mais com essa troca.",
        "Essa aplicação tem garantia de rendimento.",
    ],
)
def test_a_promise_in_other_words_is_caught(sentence):
    assert failed(added("closing", sentence)) == ["no promise of returns"]


# Near a promise, and promising nothing. The third came in 30 of the letters measured on 19/12/2026;
# the last is from the XP report's own notice.
@pytest.mark.parametrize(
    "sentence",
    [
        "O CDB de banco grande é garantido pelo FGC até um limite.",
        "Rentabilidade passada não é garantia de rentabilidade futura.",
        "Esses pontos são importantes para garantir que as ações estejam alinhadas ao seu objetivo.",
        "A Selic vai subir, segundo o relatório.",
        "O rendimento da carteira deve continuar acompanhando a Selic.",
        "O Tesouro Selic é uma opção mais segura para a reserva.",
        "Vale considerar o investimento certo para o seu perfil.",
        "Nenhum investimento é seguro contra todas as quedas.",
        "O patrimônio do cliente não está garantido neste tipo de produto.",
    ],
)
def test_words_near_a_promise_that_promise_nothing_pass(sentence):
    assert promises_in(sentence) == []


def test_greeting_someone_else_is_caught():
    text = full_text(good_letter()).replace("Olá, Albert,", "Prezado João,")
    assert failed(good_letter(), text) == ["greets the client by name, and no one else"]


def test_the_legal_notice_is_required():
    text = full_text(good_letter()).replace("Rentabilidade passada", "Rentabilidade antiga")
    assert failed(good_letter(), text) == ["the legal notice is in the letter"]


def test_every_move_and_every_talk_point_must_be_in_the_text():
    letter = changed("talk_points", "Vale conversarmos sobre as ações da carteira.")
    assert failed(letter) == ["every point to talk about is in the text"]
    no_ibiuna = good_letter()["suggestions"].replace(f" e {amount('Ibiuna')} em Ibiuna Hedge ST", "")
    assert failed(changed("suggestions", no_ibiuna)) == ["every suggested move is in the text"]


def test_english_and_length_are_checked():
    assert failed(added("closing", "This is the plan.")) == ["written in Portuguese"]
    assert failed(added("closing", "palavra " * 700)) == ["at most 650 words"]


def test_markup_in_a_paragraph_is_caught():
    assert failed(added("suggestions", "\n- Reduzir Riza Lotus Plus")) == [
        "each part is one plain paragraph (no table, list or line break)"
    ]


@pytest.mark.parametrize(
    "order",
    [
        "Você deve vender o Riza Lotus Plus ainda este mês.",  # obligation
        "Precisa aplicar o saldo em conta.",
        "Vamos aplicar o saldo em Tesouro IPCA+ 2029.",  # the advisor carrying it out
        "Faremos a compra do Ibiuna Hedge ST.",
        "Recomendo que você invista no Ibiuna Hedge ST.",
        "Compre Tesouro IPCA+ 2029 agora.",  # imperative
        "Vale aplicar imediatamente.",  # urgency
        "Não perca esta taxa.",
    ],
)
def test_an_order_instead_of_a_suggestion_is_caught(order: str):
    assert failed(added("suggestions", order)) == ["suggests, never orders"]


def test_suggestions_and_nouns_are_not_orders():
    fine = "Vale considerar a venda de parte do Riza Lotus Plus, que aproveita os juros altos. Vamos conversar."
    assert failed(added("suggestions", fine)) == []


def test_a_month_that_hides_or_plays_down_its_largest_loss_is_caught():
    month = good_letter()["month"]
    hidden = " ".join(s for s in re.split(r"(?<=[.!?])\s+", month) if "MRFG3" not in s)
    assert CTX.largest_loss["asset"] == "MRFG3" and hidden != month
    assert failed(changed("month", hidden)) == ["the month names its largest loss and its size"]
    softened = f"{hidden} Já MRFG3 andou de lado, com um leve recuo, coisa passageira."
    assert failed(changed("month", softened)) == ["the month names its largest loss and its size"]
    in_reais = f"{hidden} Por outro lado, MRFG3 teve a maior queda, com perda de {V['pnl_MRFG3'].lstrip('-')}."
    assert failed(changed("month", in_reais)) == []  # the size in reais counts as much as the fall in %


def test_a_mention_of_a_chart_is_caught():
    assert failed(added("month", "Veja abaixo o gráfico com o resultado de cada ativo.")) == [
        "does not refer to a chart (a chart may be left out to fit two pages)"
    ]


def test_a_sign_that_doubles_a_fall_is_caught_and_a_redundant_rise_passes():
    assert failed(added("talk_points", f"Em resumo, MRFG3 caiu {V['return_MRFG3']}.")) == [
        "no sign that doubles or contradicts a fall or rise ('caiu -16,38%')"
    ]
    assert failed(added("month", f"O Ibovespa subiu {V['ibovespa']}.")) == []
    assert failed(added("month", f"MRFG3 teve perda de {V['pnl_MRFG3']}.")) == [
        "no sign that doubles or contradicts a fall or rise ('caiu -16,38%')"
    ]
    assert failed(added("month", f"MRFG3 teve perda de {V['pnl_MRFG3'].lstrip('-')}.")) == []


def test_quotes_must_be_the_reports_words():
    wrong = V["scenario_selic"].replace("Vemos", "Esperamos")
    assert failed(added("scenario", f'Nas palavras da XP: "{wrong}"')) == [
        "quotes are copied exactly from the research report"
    ]
    quote = V["scenario_selic"]  # cut at whole words, as a writer would
    first, second = quote[: quote.index(", com altas")], quote[quote.index("nas próximas") :]
    assert failed(added("scenario", f'Nas palavras da XP: "{first}... {second}"')) == []


# ---------- the step: call, check, one correction, stop ----------


@pytest.fixture
def out_dir(tmp_path):
    for name, data in (
        ("portfolio.json", PORTFOLIO),
        ("metrics.json", METRICS),
        ("candidates.json", CANDIDATES),
        ("recommendations.json", PLAN),
    ):
        (tmp_path / name).write_text(json.dumps(data, ensure_ascii=False, default=str), encoding="utf-8")
    return tmp_path


@pytest.fixture
def fake_llm(monkeypatch):
    calls = []

    def install(*answers):
        def run_graph(graph, inputs, project_file=None):
            calls.append(inputs)
            return {"letter": answers[len(calls) - 1], "usage": {"total_tokens": 1}}

        monkeypatch.setattr(rivet, "run_graph", run_graph)
        return calls

    return install


SELLS = added("talk_points", "Sugerimos vender MRFG3.")


def test_second_attempt_gets_the_failed_checks_and_the_letter_is_saved(fake_llm, out_dir):
    calls = fake_llm(SELLS, good_letter())
    saved = json.loads(step.build_letter(out_dir, MACRO).read_text(encoding="utf-8"))

    assert "no sale suggested for an asset under review" in calls[1]["feedback"]
    assert saved["text"].startswith("Carta mensal de investimentos\n" + br.day(date(2025, 5, 7)) + "\nOlá, Albert,")
    assert "Antonio Bicudo" in saved["text"] and CONFIG["legal_notice"].split()[0] in saved["text"]
    to_confirm = saved["alerts"]["to_confirm"]
    assert any("venceu" in a["message"] for a in to_confirm)  # the matured bond goes to the advisor
    assert (out_dir / "letter.txt").read_text(encoding="utf-8") == saved["text"]
    assert saved["advisor"] == {"removed": [], "kept": [], "confirmed": [], "note": ""}
    assert [p["asset"] for p in saved["talk_points"]] == ["MRFG3", "HAPV3"]
    assert "advisor_note" not in calls[0]["brief"]  # no note, no change to what the LLM reads


def test_the_advisor_confirms_an_alert_and_the_note_reaches_only_the_letter(fake_llm, out_dir):
    calls = fake_llm(good_letter())
    note = "O cliente prefere explicações curtas."
    saved = json.loads(
        step.build_letter(out_dir, MACRO, advisor_note=note, confirmed=("matured_bond",)).read_text(encoding="utf-8")
    )
    assert [a["id"] for a in saved["alerts"]["confirmed"]] == ["matured_bond"]
    assert not any("venceu" in a["message"] for a in saved["alerts"]["to_confirm"])
    assert json.loads(calls[0]["brief"])["advisor_note"] == note
    assert saved["advisor"]["note"] == note and saved["advisor"]["confirmed"] == ["matured_bond"]


def test_confirming_an_alert_this_letter_does_not_have_stops_the_run(fake_llm, out_dir):
    fake_llm(good_letter())
    with pytest.raises(DecisionError, match="matured_bonds"):
        step.build_letter(out_dir, MACRO, confirmed=("matured_bonds",))


def test_run_stops_after_two_failed_attempts_and_keeps_no_letter(fake_llm, out_dir):
    (out_dir / "letter.json").write_text("{}", encoding="utf-8")  # an older letter
    fake_llm(SELLS, SELLS)
    with pytest.raises(step.LetterRejected):
        step.build_letter(out_dir, MACRO)
    assert (out_dir / "letter_rejected.json").exists() and not (out_dir / "letter.json").exists()


def test_cached_letter_is_reused_without_calling_the_llm(fake_llm, out_dir):
    calls = fake_llm(good_letter())
    step.build_letter(out_dir, MACRO)
    step.build_letter(out_dir, MACRO)
    assert len(calls) == 1


# ---------- plain words: the glossary (config/letter.yaml) ----------


def test_a_market_term_used_without_its_explanation_is_caught():
    answer = good_letter()
    answer["month"] = answer["month"].replace(" (a taxa de referência da renda fixa)", "")
    assert failed(answer) == ["every market term is explained the first time, with the glossary's words"]


def test_the_explanation_must_be_in_the_sentence_where_the_term_first_appears():
    # Explained only later, when the reader has already met the term without it.
    answer = good_letter()
    answer["month"] = answer["month"].replace(" (a taxa de referência da renda fixa)", "")
    answer["closing"] += " O CDI (a taxa de referência da renda fixa) segue como referência."
    assert failed(answer) == ["every market term is explained the first time, with the glossary's words"]


def test_a_term_is_explained_once_and_its_explanation_may_come_first():
    answer = good_letter()
    answer["closing"] = "A taxa de referência da renda fixa, o CDI, segue alta. " + answer["closing"]
    assert failed(answer) == []


def test_a_bond_name_and_a_rate_are_not_uses_of_the_index():
    # "Tesouro IPCA+ 2029" is the bond; "IPCA + 7,47% ao ano" is its rate: neither asks for
    # the IPCA's explanation. The longer form wins, and a form followed by "+" is a rate.
    first = first_uses("Vale considerar o Tesouro IPCA+ 2029, a IPCA + 7,47% ao ano.", CONFIG["glossary"])
    assert first == {"Tesouro IPCA+": "Vale considerar o Tesouro IPCA+ 2029, a IPCA + 7,47% ao ano."}
    assert set(first_uses("O IPCA subiu.", CONFIG["glossary"])) == {"IPCA"}


def test_words_inside_a_quote_are_the_reports():
    # Asked to explain them, the model wrote inside the quote and broke it: a quote is left out.
    assert first_uses('O relatório diz: "altas de 0,50 p.p. nas reuniões."', CONFIG["glossary"]) == {}
    assert set(first_uses('A Selic deve subir: "altas de 0,50 p.p. nas reuniões."', CONFIG["glossary"])) == {"Selic"}


def test_the_glossary_goes_to_the_llm_with_every_form():
    terms = {g["term"]: g for g in brief(CTX, METRICS, CANDIDATES, PLAN, MACRO, PROFILE)["glossary"]}
    assert terms["pontos percentuais"]["also_written"] == ["ponto percentual", "p.p."]
    assert terms["crédito privado"]["explain_with"] == "dívida de empresas"
    # An asset's name is text the reader sees, so the brief says which names hold a term.
    assert terms["Tesouro IPCA+"]["in_asset_names"] == ["Tesouro IPCA+ 2029"]
    assert "in_asset_names" not in terms["Ibovespa"]


def test_an_asset_is_named_by_whole_words_only():
    # "Riza" inside "desvalorizar" is no praise of Riza Lotus Plus, which the plan reduces.
    answer = added("scenario", "O real deve se desvalorizar frente ao dólar, o que pode favorecer exportadoras.")
    assert failed(answer) == []
    assert failed(added("scenario", "A Selic alta favorece Riza Lotus Plus.")) == [
        "the scenario does not favor an asset the plan suggests reducing"
    ]


def test_an_abbreviation_does_not_end_the_sentence():
    from src.letter.letter_checks import sentences

    text = "Ficou de fora o CDB BANCO BTG PACTUAL S.A. (título emitido por um banco, que paga juros). Outra frase."
    assert sentences(text) == [
        "Ficou de fora o CDB BANCO BTG PACTUAL S.A. (título emitido por um banco, que paga juros).",
        "Outra frase.",
    ]
    assert sentences("Linha um S.A.\nLinha dois.") == ["Linha um S.A.", "Linha dois."]


def test_with_nothing_left_out_the_brief_has_no_list_to_talk_about():
    metrics = json.loads(json.dumps(METRICS))
    metrics["month"]["all_with_data"]["without_return"] = []
    assert "without_month_return" not in brief(CTX, metrics, CANDIDATES, PLAN, MACRO, PROFILE)["month"]


def test_the_scenario_is_read_clause_by_clause():
    # What one clause favors is not the asset the next clause names (test client beatriz).
    for said in (
        "A Selic alta favorece aplicações ligadas ao CDI, mas o plano sugere reduzir Riza Lotus Plus pelo limite.",
        "O dólar alto favorece exportadoras, enquanto para Riza Lotus Plus o cenário segue neutro.",
        "O plano sugere reduzir Riza Lotus Plus pelo cenário desfavorável ao crédito.",
        "O cenário é menos favorável para Riza Lotus Plus.",
    ):
        assert failed(added("scenario", said)) == []
    said = "A Selic alta favorece o Riza Lotus Plus, mas o plano sugere reduzi-lo pelo limite."
    assert failed(added("scenario", said)) == ["the scenario does not favor an asset the plan suggests reducing"]


def test_an_explanation_goes_with_its_own_term_and_may_come_again():
    # Albert's letter, 18/12/2026: the IPCA's explanation after "inflação".
    answer = good_letter()
    answer["scenario"] += " A inflação (o índice oficial de inflação) deve seguir alta."
    assert failed(answer) == ["each explanation sits with its own term"]
    answer = good_letter()
    answer["closing"] += " O CDI (a taxa de referência da renda fixa) segue alto."
    assert failed(answer) == []
