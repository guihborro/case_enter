"""The advisor's decisions (advisor.yaml): read and checked, then applied by steps 4 and 5."""

import pytest

from src.decisions import FILE_NAME, MAX_NOTE_CHARS, DecisionError, Decisions, load_decisions, parse_decisions
from src.recommend.plan_checks import run_all_checks
from src.rules.candidates import apply_advisor
from tests.test_plan import CANDIDATES, buy, cid, plan, reduce

CDB = cid("CDB de banco grande", "buy")
RIZA = cid("Riza", "reduce")
BRAVE = cid("Brave", "reduce")
IBIUNA = cid("Ibiuna", "buy")
FIXED_INCOME_BUYS = tuple(
    c["id"] for c in CANDIDATES["candidates"] if c["action"] == "buy" and c["asset_class"] == "fixed_income"
)


def failed(answer: dict, candidates: dict) -> list[str]:
    return [c.name for c in run_all_checks(answer, candidates)[1] if not c.passed]


# ---------- the file ----------


def test_a_full_file_is_read_and_no_file_means_no_decision(tmp_path):
    assert not load_decisions(tmp_path)
    (tmp_path / FILE_NAME).write_text(
        'remove: [C3]\nkeep: ["Riza Lotus Plus"]\nconfirmed: [matured_bond]\nnote: "Prefere   textos curtos."\n',
        encoding="utf-8",
    )
    decisions = load_decisions(tmp_path)
    assert decisions == Decisions(("C3",), ("Riza Lotus Plus",), ("matured_bond",), "Prefere textos curtos.")
    assert decisions.as_dict()["remove"] == ["C3"]


@pytest.mark.parametrize(
    ("content", "message"),
    [
        ({"remover": ["C3"]}, "unknown keys"),  # a typo in a key is not ignored
        ({"remove": "C3"}, "must be a list"),
        ({"keep": [3]}, "must be a list"),
        ({"note": ["curto"]}, "must be text"),
        ({"note": "x" * (MAX_NOTE_CHARS + 1)}, "at most"),
        (["C3"], "must have keys"),
    ],
)
def test_a_malformed_file_stops_the_run(content: object, message: str):
    with pytest.raises(DecisionError, match=message):
        parse_decisions(content)


# ---------- step 4: what the plan may use ----------


def test_a_removed_candidate_leaves_the_list_and_the_others_keep_their_ids():
    result = apply_advisor(CANDIDATES, remove=(CDB,))
    ids = [c["id"] for c in result["candidates"]]
    assert CDB not in ids and ids == [c["id"] for c in CANDIDATES["candidates"] if c["id"] != CDB]
    assert result["advisor"]["removed"] == [{"id": CDB, "action": "buy", "asset": "CDB de banco grande"}]


def test_a_kept_holding_is_no_longer_reduced():
    # Brave is reduced for the scenario (rating not confirmed, research unfavorable): judgment.
    result = apply_advisor(CANDIDATES, keep=("Brave I",))
    assert BRAVE not in [c["id"] for c in result["candidates"]]
    assert result["advisor"]["kept"] == [{"asset": "Brave I FIC FIM CP", "reduction_left_out": BRAVE}]
    # The plan no longer has to reduce Brave; Riza takes what the month allows (R$ 22,000).
    answer = plan([reduce("Riza", 22000)], [buy("Tesouro Selic", 51), buy("Tesouro IPCA+", 38), buy("Ibiuna", 11)])
    assert failed(answer, result) == []


# ---------- step 4: never past the profile ----------


def test_the_limits_are_recorded_for_the_advisor_sheet():
    limits = apply_advisor(CANDIDATES)["advisor"]["limits"]
    assert limits["required"] == [RIZA]  # above the private credit and single position caps
    assert {g["class"]: g["ids"] for g in limits["keep_one_of"]} == {
        "fixed_income": list(FIXED_INCOME_BUYS),
        "multimarket": [IBIUNA],  # the only multimarket purchase
        "cash": [c["id"] for c in CANDIDATES["candidates"] if c["action"] == "buy"],
    }


@pytest.mark.parametrize(
    ("remove", "keep", "message"),
    [
        ((), ("Riza Lotus Plus",), "fixes a profile limit"),  # private credit above its cap
        ((RIZA,), (), "a reduction of Riza.*use 'keep'"),  # a reduction leaves only through keep
        (FIXED_INCOME_BUYS, (), "every purchase of fixed_income, which is below its band"),
        ((IBIUNA,), (), "every purchase of multimarket, which is below its band"),
        (tuple(c["id"] for c in CANDIDATES["candidates"] if c["action"] == "buy"), (), "money to invest"),
    ],
)
def test_a_decision_past_the_profile_stops_the_run(remove: tuple, keep: tuple, message: str):
    with pytest.raises(DecisionError, match=message):
        apply_advisor(CANDIDATES, remove=remove, keep=keep)


def test_the_advisor_may_choose_among_the_purchases_and_the_last_one_becomes_required():
    result = apply_advisor(CANDIDATES, remove=FIXED_INCOME_BUYS[:-1])
    groups = {g["class"]: g["ids"] for g in result["advisor"]["limits"]["keep_one_of"]}
    assert groups["fixed_income"] == [FIXED_INCOME_BUYS[-1]]


@pytest.mark.parametrize(
    ("remove", "keep", "message"),
    [
        (("C99",), (), "'remove' has \\['C99'\\]"),
        ((), ("Tesouro IPCA+",), "names 0 holdings"),  # not a holding
        ((), ("C",), "names 2 holdings"),  # CDB BANCO C6 and Constellation
    ],
)
def test_a_decision_that_matches_nothing_stops_the_run(remove: tuple, keep: tuple, message: str):
    with pytest.raises(DecisionError, match=message):
        apply_advisor(CANDIDATES, remove=remove, keep=keep)


# ---------- step 5: the plan without what was removed ----------


def test_with_nothing_to_buy_the_reductions_wait_in_cash():
    only_reductions = plan([reduce("Riza", 10000), reduce("Brave", 12000)])
    assert failed(only_reductions, CANDIDATES) == [  # purchases were possible
        "every class below its band gets a purchase",
        "fixed_income: not further from its band",
        "cash: not further from its band",
    ]
    # Only when the profile's rules find nothing to buy: the advisor cannot remove them all (above).
    nothing_to_buy = {**CANDIDATES, "candidates": [c for c in CANDIDATES["candidates"] if c["action"] == "reduce"]}
    assert failed(only_reductions, nothing_to_buy) == []
