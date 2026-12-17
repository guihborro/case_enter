"""The advisor's decisions (advisor.yaml): read and checked, then applied by steps 4 and 5."""

import pytest

from src.decisions import FILE_NAME, MAX_NOTE_CHARS, DecisionError, Decisions, load_decisions, parse_decisions
from src.recommend.plan_checks import run_all_checks
from src.rules.candidates import apply_advisor
from tests.test_plan import CANDIDATES, buy, cid, plan, reduce

CDB = cid("CDB de banco grande", "buy")
RIZA = cid("Riza", "reduce")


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
    result = apply_advisor(CANDIDATES, keep=("Riza Lotus Plus",))
    assert RIZA not in [c["id"] for c in result["candidates"]]
    assert result["advisor"]["kept"] == [
        {"asset": "Riza Lotus Plus Advisory FIC FIRF REF DI CP", "reduction_left_out": RIZA}
    ]
    # The plan no longer has to reduce Riza; the budget is the cash plus Brave's reduction.
    answer = plan([reduce("Brave", 12000)], [buy("Tesouro Selic", 51), buy("Tesouro IPCA+", 38), buy("Ibiuna", 11)])
    assert failed(answer, result) == []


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


def test_with_no_purchase_left_the_reductions_wait_in_cash():
    only_reductions = plan([reduce("Riza", 10000), reduce("Brave", 12000)])
    assert failed(only_reductions, CANDIDATES) == [  # purchases were possible
        "fixed_income: not further from its band",
        "cash: not further from its band",
    ]

    buys = tuple(c["id"] for c in CANDIDATES["candidates"] if c["action"] == "buy")
    assert failed(only_reductions, apply_advisor(CANDIDATES, remove=buys)) == []
