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
from src.recommend.plan_checks import limits_after_plan, priced_moves, run_all_checks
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
        "analysis": "Fixed income and multimarket are below their bands; cash is above.",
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
    # Without Riza: Brave takes what the month allows (R$ 22,000), and every other check passes.
    answer = plan([reduce("Brave", 22000)], [buy("Tesouro Selic", 51), buy("Tesouro IPCA+", 38), buy("Ibiuna", 11)])
    assert failed(answer) == ["every reduction code asked for is in the plan"]


def test_money_taken_from_a_class_below_its_band_must_go_back_to_it():
    # R$ 40,000 out of fixed income, only R$ 25,500 back in it.
    answer = plan(
        [reduce("Riza", 20000), reduce("Brave", 20000)], [buy("Ibiuna", 60), buy("WEGE3", 7), buy("Tesouro Selic", 33)]
    )
    assert failed(answer) == [
        "no money to a class inside its band while one below stays under its floor",
        "no purchase in a class above the middle of its band",  # WEGE3: stocks are above their middle
        "fixed_income: not further from its band",
    ]


def test_every_class_below_its_band_gets_a_purchase():
    # Fixed income and multimarket are both below their bands; all the money goes to fixed income.
    answer = plan([reduce("Riza", 10000), reduce("Brave", 12000)], [buy("Tesouro Selic", 60), buy("Tesouro IPCA+", 40)])
    assert failed(answer) == ["every class below its band gets a purchase"]


def test_no_stock_is_bought_while_a_class_stays_under_its_floor():
    # Fixed income needs R$ 3,242.00 to reach its floor and gets nothing: the stock must wait.
    answer = plan(
        [reduce("Riza", 10000), reduce("Brave", 12000)],
        [buy("Ibiuna", 20), buy("WEGE3", 7), buy("Tesouro Selic", 2), buy("Tesouro IPCA+", 71)],
    )
    assert "no money to a class inside its band while one below stays under its floor" not in failed(answer)
    answer = plan([reduce("Riza", 10000), reduce("Brave", 12000)], [buy("Ibiuna", 93), buy("WEGE3", 7)])
    assert "no money to a class inside its band while one below stays under its floor" in failed(answer)


def test_what_the_plan_leaves_above_the_profile_limits_and_for_how_many_letters():
    # Equity R$ 386,858.82. Private credit (Riza + Brave, R$ 168,746.16) is R$ 52,688.51 above its
    # 30% cap, and Riza alone R$ 18,806.97 above the 20% cap for one asset. The plan reduces
    # R$ 22,000 this month (R$ 10,000 of it from Riza): both are still above, and each fits in
    # one more letter at the monthly limit of R$ 77,371.76.
    moves = priced_moves(Plan.model_validate(GOOD), CANDIDATES)
    left = {row["limit"]: row for row in limits_after_plan(CANDIDATES, moves)}
    assert set(left) == {"private_credit", "single_position"}
    assert left["private_credit"]["excess_after_brl"] == pytest.approx(30688.51, abs=0.02)
    assert left["private_credit"]["share_after_pct"] == pytest.approx(37.93, abs=0.01)
    assert left["single_position"]["excess_after_brl"] == pytest.approx(8806.97, abs=0.02)
    assert [left[k]["more_letters"] for k in ("private_credit", "single_position")] == [1, 1]
    # Cash ends at 5.0%: R$ 29.68 above the band is rounding, not a limit to fix.
    assert "class_band" not in left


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


def test_a_name_with_digits_is_not_a_number():
    # A bond's maturity and a B3 ticker are part of the name (the scenario evaluation found them rejected).
    answer = copy.deepcopy(GOOD)
    bond = next(c["asset"] for c in CANDIDATES["candidates"] if c["asset"].startswith("Tesouro IPCA+"))
    answer["purchases"][1]["rationale"] = f"{bond} protects purchasing power, as WEGE3 does not."
    assert failed(answer) == []
    answer["purchases"][1]["rationale"] = f"{bond} pays IPCA plus 7.47%."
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
    assert brief["limits"]["reductions_reinvestable_this_month_brl"] == 22000  # 22,042.08 in R$ 100 steps
    assert brief["limits"]["max_purchases"] == 3  # 5 moves, 2 of them the reductions
    assert brief["limits"]["purchase_budget_brl"] == 77300  # with R$ 22,000 of reductions
    assert "Albert" not in text and "MRFG3" not in text  # no name, no items under review
    fixed_income = next(a for a in brief["allocation"] if a["asset_class"] == "fixed_income")
    assert fixed_income["band_middle_pct"] == 62.5  # band 55-70
    selic = next(c for c in brief["candidates"] if c["asset"].startswith("Tesouro Selic"))
    assert selic["research_why"] == ["favorable: A higher Selic raises what CDI-linked bonds pay."]
    # Each bond may take R$ 61,270.82 (79% of the budget), but another bond is as favorable: 60%.
    assert (selic["min_share_pct"], selic["max_share_pct"]) == (2, 60)
    ibiuna = next(c for c in brief["candidates"] if c["asset"].startswith("Ibiuna"))
    assert (ibiuna["min_share_pct"], ibiuna["max_share_pct"]) == (2, 60)  # R$ 46,427.80 of room


def test_each_move_carries_the_research_behind_it_with_the_reports_quote():
    brave = next(c for c in CANDIDATES["candidates"] if c["asset"].startswith("Brave"))
    [behind] = step.research_behind(brave, CANDIDATES)
    assert (behind["rule"], behind["theme"], behind["effect"]) == ("M3", "activity", "unfavorable")
    assert behind["quote"] == next(r["evidence"] for r in CANDIDATES["research"]["active_rules"] if r["id"] == "M3")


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


def test_one_product_does_not_take_most_of_the_budget_while_its_class_has_another_as_good():
    # Found on the first run of the new prompt: 79% of Albert's budget in Tesouro IPCA+ 2029,
    # while CDB and Tesouro Selic were as favorable in the same class.
    answer = plan([reduce("Riza", 9000), reduce("Brave", 13000)], [buy("Tesouro IPCA+", 79), buy("Ibiuna", 21)])
    assert failed(answer) == ["no product above 60% of the budget while its class has another as good"]
    # Ibiuna is the only multimarket candidate: it may take more than 60%.
    answer = plan(
        [reduce("Riza", 9000), reduce("Brave", 13000)], [buy("Ibiuna", 61), buy("Tesouro IPCA+", 20), buy("CDB", 19)]
    )
    assert "no product above 60% of the budget while its class has another as good" not in failed(answer)


def test_the_reductions_use_what_the_month_allows():
    # Albert's month lets R$ 22,042.08 of reductions be reinvested: R$ 22,000 in R$ 100 steps.
    short = plan(
        [reduce("Riza", 9000), reduce("Brave", 9000)],
        [buy("Tesouro Selic", 51), buy("Tesouro IPCA+", 38), buy("Ibiuna", 11)],
    )
    assert "the reductions use what the month allows" in failed(short)
    assert "the reductions use what the month allows" not in failed(GOOD)  # R$ 10,000 + R$ 12,000


def test_no_purchase_in_a_class_above_the_middle_of_its_band():
    # Stocks are 23.54% of Albert's equity, above the middle of their 15-25% band (20%).
    answer = plan(
        [reduce("Riza", 10000), reduce("Brave", 12000)],
        [buy("Tesouro Selic", 50), buy("Tesouro IPCA+", 44), buy("WEGE3", 6)],
    )
    assert "no purchase in a class above the middle of its band" in failed(answer)
    assert "no purchase in a class above the middle of its band" not in failed(GOOD)
