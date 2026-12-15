"""Step 1 flow, with the LLM replaced by canned answers (no API call)."""

import copy
import json
from pathlib import Path

import pytest

from src.ingest import statement as step

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = json.loads((ROOT / "tests" / "fixtures" / "albert_statement.json").read_text(encoding="utf-8"))
CLIENT_DIR = ROOT / "data" / "clients" / "albert"


def wrong_total():
    data = copy.deepcopy(GOLDEN)
    data["stocks_total"]["value"] = 60611.79  # the digit the real model misread
    return data


@pytest.fixture
def fake_llm(monkeypatch):
    """Replace the Rivet call; answers are returned in order and calls are recorded."""
    calls = []

    def install(*answers):
        def run_graph(graph, inputs, project_file=None):
            calls.append(inputs)
            return {"statement": answers[len(calls) - 1], "usage": {"total_tokens": 1}}

        monkeypatch.setattr(step.rivet, "run_graph", run_graph)
        return calls

    return install


def test_second_attempt_gets_the_failed_checks_and_can_fix_them(fake_llm, tmp_path):
    calls = fake_llm(wrong_total(), GOLDEN)
    out = step.build_portfolio(CLIENT_DIR, tmp_path)

    assert out.name == "portfolio.json"
    assert calls[0]["feedback"] == ""
    assert "stocks: positions add up to the section total" in calls[1]["feedback"]
    assert "60611.79" in calls[1]["feedback"]  # the model sees its previous answer
    saved = json.loads(out.read_text(encoding="utf-8"))
    assert [a["attempt"] for a in saved["extraction"]["attempts"]] == [1, 2]
    assert saved["checks"]["failed"] == 0


def test_run_stops_after_two_failed_attempts(fake_llm, tmp_path):
    fake_llm(wrong_total(), wrong_total())
    with pytest.raises(step.StatementRejected):
        step.build_portfolio(CLIENT_DIR, tmp_path)
    assert (tmp_path / "portfolio_rejected.json").exists()
    assert not (tmp_path / "portfolio.json").exists()


def test_cached_answer_is_reused_without_calling_the_llm(fake_llm, tmp_path):
    calls = fake_llm(GOLDEN)
    step.build_portfolio(CLIENT_DIR, tmp_path)
    step.build_portfolio(CLIENT_DIR, tmp_path)
    assert len(calls) == 1
