"""Step 5 (candidates -> recommendations.json), with the LLM replaced by canned answers.

Albert's candidates with the research view, as in test_candidates.py: fixed
income 54.16% (band 55-70), multimarket 3.0% (5-15), equity 23.54% (15-25),
cash 19.3% (0-5); R$ 55,329.68 of cash above its band; monthly limit R$ 77,371.76.
Riza (caps) and Brave (unconfirmed credit, unfavorable research) are reduce candidates.
"""

import copy
import json

import pytest

from src.llm import rivet
from src.recommend import plan as step
from src.recommend.plan_checks import priced_moves, run_all_checks
from src.recommend.plan_schema import Plan
from tests.test_candidates import MACRO, run

CANDIDATES = run(MACRO)


def cid(asset: str, action: str) -> str:
    return next(c["id"] for c in CANDIDATES["candidates"] if c["asset"].startswith(asset) and c["action"] == action)


def reduce(asset: str, amount: float) -> dict:
    return {"candidate_id": cid(asset, "reduce"), "amount_brl": amount, "rationale": "It breaks a profile limit."}


def buy(asset: str, share: int) -> dict:
    return {"candidate_id": cid(asset, "buy"), "share_pct": share, "rationale": "It fits the profile."}


def plan(reductions=(), purchases=()) -> dict:
    return {
        "summary": "Put idle cash to work and lower private credit.",
        "reductions": list(reductions),
        "purchases": list(purchases),
    }


# Reduce Riza and Brave by what can be reinvested this month (R$ 22,000); the budget is
# min(77,371.76, 55,329.68 + 22,000) rounded down to R$ 100 = R$ 77,300, split 51/38/11.
GOOD = plan(
    [reduce("Riza", 10000), reduce("Brave", 12000)],
    [buy("Tesouro Selic", 51), buy("Tesouro IPCA+", 38), buy("Ibiuna", 11)],
)


def failed(answer: dict) -> list[str]:
    _, checks = run_all_checks(answer, CANDIDATES)
    return [c.name for c in checks if not c.passed]


def amounts(answer: dict) -> dict:
    return {m["asset"][:13]: m["amount_brl"] for m in priced_moves(Plan.model_validate(answer), CANDIDATES)}


# ---------- amounts are computed by code ----------


def test_purchases_split_the_budget_and_add_up_to_it_exactly():
    # 51% = 39,423 -> 39,400; 38% = 29,374 -> 29,300; 11% = 8,503 -> 8,500; the R$ 100 left
    # by rounding goes to the largest purchase.
    assert amounts(GOOD) == {
        "Riza Lotus Pl": 10000,
        "Brave I FIC F": 12000,
        "Tesouro Selic": 39500,
        "Tesouro IPCA+": 29300,
        "Ibiuna Hedge ": 8500,
    }
    assert sum(v for k, v in amounts(GOOD).items() if not k.startswith(("Riza", "Brave"))) == 77300


def test_budget_is_the_idle_cash_when_there_is_no_reduction():
    only_cash = plan(purchases=[buy("Tesouro Selic", 100)])
    assert amounts(only_cash) == {"Tesouro Selic": 55300}  # 55,329.68 rounded down


# ---------- checks ----------


def test_a_plan_within_every_limit_passes():
    assert failed(GOOD) == []


def test_reduction_must_be_a_round_hundred():
    answer = copy.deepcopy(GOOD)
    answer["reductions"][0]["amount_brl"] = 10050
    assert failed(answer) == [f"{cid('Riza', 'reduce')}: amount is a multiple of R$ 100"]


def test_reduction_above_the_candidates_maximum_is_caught():
    answer = copy.deepcopy(GOOD)
    answer["reductions"][0]["amount_brl"] = 60000  # Riza may go down by R$ 52,688.51 at most
    assert f"{cid('Riza', 'reduce')}: amount between the candidate's minimum and maximum" in failed(answer)


def test_purchase_above_the_candidates_maximum_is_caught():
    # 61% of R$ 77,300 is R$ 47,153 for Ibiuna, whose maximum is R$ 46,427.80.
    answer = plan([reduce("Riza", 10000), reduce("Brave", 12000)], [buy("Ibiuna", 61), buy("Tesouro Selic", 39)])
    assert f"{cid('Ibiuna', 'buy')}: amount between the candidate's minimum and maximum" in failed(answer)


def test_shares_must_add_up_to_100():
    answer = plan(
        [reduce("Riza", 10000), reduce("Brave", 12000)],
        [buy("Tesouro Selic", 50), buy("Tesouro IPCA+", 38), buy("Ibiuna", 11)],
    )
    assert failed(answer) == ["purchase shares add up to 100%"]


def test_an_id_that_is_not_a_candidate_is_caught():
    answer = copy.deepcopy(GOOD)
    answer["purchases"][2]["candidate_id"] = "C99"
    assert "C99: is a buy candidate" in failed(answer)


def test_a_reduce_candidate_cannot_be_bought():
    answer = copy.deepcopy(GOOD)
    answer["purchases"][2]["candidate_id"] = cid("Riza", "reduce")
    assert f"{cid('Riza', 'reduce')}: is a buy candidate" in failed(answer)


def test_a_candidate_chosen_twice_is_caught():
    answer = plan([reduce("Riza", 10000), reduce("Brave", 12000)], [buy("Tesouro Selic", 50), buy("Tesouro Selic", 50)])
    assert "each candidate chosen at most once" in failed(answer)


def test_every_reduction_asked_for_must_be_in_the_plan():
    # Without Riza: reductions R$ 12,000, budget R$ 67,300, and every other check passes.
    answer = plan([reduce("Brave", 12000)], [buy("Tesouro Selic", 51), buy("Tesouro IPCA+", 38), buy("Ibiuna", 11)])
    assert failed(answer) == ["every reduction code asked for is in the plan"]


def test_money_taken_from_a_class_below_its_band_must_go_back_to_it():
    # R$ 40,000 out of fixed income, only R$ 25,500 back in it.
    answer = plan(
        [reduce("Riza", 20000), reduce("Brave", 20000)], [buy("Ibiuna", 60), buy("WEGE3", 7), buy("Tesouro Selic", 33)]
    )
    assert failed(answer) == ["fixed_income: not further from its band"]


def test_purchases_in_one_class_share_its_room():
    # Each stock may take up to R$ 5,659.88, but the equity class has that much room in total.
    answer = plan(
        [reduce("Riza", 10000), reduce("Brave", 12000)],
        [buy("Tesouro Selic", 79), buy("WEGE3", 7), buy("ABEV3", 7), buy("ITUB4", 7)],
    )
    assert "equity: not further from its band" in failed(answer)


def test_numbers_in_the_text_are_caught():
    answer = copy.deepcopy(GOOD)
    answer["purchases"][0]["rationale"] = "Selic at 14.75% pays well."
    assert failed(answer) == ["no numbers in the summary and rationales"]


def test_plan_needs_one_to_five_moves():
    assert "from 1 to 5 moves" in failed(plan())
    six = plan(
        [reduce("Riza", 10000), reduce("Brave", 12000)],
        [buy("Tesouro Selic", 40), buy("Tesouro IPCA+", 30), buy("CDB", 19), buy("Ibiuna", 11)],
    )
    assert "from 1 to 5 moves" in failed(six)


# ---------- what the LLM sees ----------


def test_brief_has_the_candidates_and_limits_but_no_client_data():
    brief = step.brief(CANDIDATES, MACRO)
    text = json.dumps(brief, ensure_ascii=False)
    assert [c["id"] for c in brief["candidates"]] == [c["id"] for c in CANDIDATES["candidates"]]
    assert brief["limits"]["cash_above_band_brl"] == 55329.68
    assert brief["limits"]["reductions_reinvestable_this_month_brl"] == 22042.08
    assert "Albert" not in text and "MRFG3" not in text  # no name, no items under review


# ---------- flow ----------


@pytest.fixture
def candidates_file(tmp_path):
    path = tmp_path / "candidates.json"
    path.write_text(json.dumps(CANDIDATES, ensure_ascii=False), encoding="utf-8")
    return path


@pytest.fixture
def fake_llm(monkeypatch):
    calls = []

    def install(*answers):
        def run_graph(graph, inputs, project_file=None):
            calls.append(inputs)
            return {"plan": answers[len(calls) - 1], "usage": {"total_tokens": 1}}

        monkeypatch.setattr(rivet, "run_graph", run_graph)
        return calls

    return install


SHARES_99 = plan(
    [reduce("Riza", 10000), reduce("Brave", 12000)],
    [buy("Tesouro Selic", 50), buy("Tesouro IPCA+", 38), buy("Ibiuna", 11)],
)


def test_second_attempt_gets_the_failed_checks_and_can_fix_them(fake_llm, candidates_file, tmp_path):
    calls = fake_llm(SHARES_99, GOOD)
    out = step.build_recommendations(candidates_file, MACRO, tmp_path)

    assert calls[0]["feedback"] == ""
    assert "purchase shares add up to 100%: 99%" in calls[1]["feedback"]
    saved = json.loads(out.read_text(encoding="utf-8"))
    assert [(m["action"], m["asset"][:13], m["amount_brl"]) for m in saved["moves"]] == [
        ("reduce", "Riza Lotus Pl", 10000),
        ("reduce", "Brave I FIC F", 12000),
        ("buy", "Tesouro Selic", 39500),
        ("buy", "Tesouro IPCA+", 29300),
        ("buy", "Ibiuna Hedge ", 8500),
    ]
    assert saved["totals"]["purchase_budget_brl"] == 77300 == saved["totals"]["purchases_brl"]
    assert saved["allocation_after"]["cash"]["after_pct"] == 5.01
    assert [r["asset"] for r in saved["reviews"]] == [r["asset"] for r in CANDIDATES["reviews"]]


def test_run_stops_after_two_failed_attempts_and_keeps_no_plan(fake_llm, candidates_file, tmp_path):
    (tmp_path / "recommendations.json").write_text("{}", encoding="utf-8")  # an older plan
    fake_llm(SHARES_99, SHARES_99)
    with pytest.raises(step.PlanRejected):
        step.build_recommendations(candidates_file, MACRO, tmp_path)
    assert (tmp_path / "recommendations_rejected.json").exists()
    assert not (tmp_path / "recommendations.json").exists()


def test_cached_plan_is_reused_without_calling_the_llm(fake_llm, candidates_file, tmp_path):
    calls = fake_llm(GOOD)
    step.build_recommendations(candidates_file, MACRO, tmp_path)
    step.build_recommendations(candidates_file, MACRO, tmp_path)
    assert len(calls) == 1


def test_no_candidates_means_no_llm_call(fake_llm, tmp_path):
    calls = fake_llm()
    path = tmp_path / "candidates.json"
    path.write_text(json.dumps({**CANDIDATES, "candidates": []}, ensure_ascii=False), encoding="utf-8")
    saved = json.loads(step.build_recommendations(path, MACRO, tmp_path).read_text(encoding="utf-8"))
    assert calls == [] and saved["moves"] == [] and saved["reviews"] == CANDIDATES["reviews"]
