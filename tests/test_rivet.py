"""The shared LLM-step pattern and the Rivet project copies, without calling a model."""

import json

import yaml

from src.llm import checked_call, rivet
from src.llm.checked_call import call_with_checks, graph_inputs_file
from src.qa.check import Check


def test_project_with_inputs_fills_only_the_graph_inputs(tmp_path):
    inputs = {"feedback": "", "brief": "fact sheet", "response_schema": {"type": "object"}}
    path = rivet.project_with_inputs({"write_letter": inputs}, tmp_path / "demo.rivet-project", label="albert, 2025-05")

    project = yaml.safe_load(path.read_text(encoding="utf-8"))
    graphs = project["data"]["graphs"]
    defaults = {
        node["data"]["id"]: node["data"]["defaultValue"]
        for name, node in graphs["write_letter"]["nodes"].items()
        if "]:graphInput " in name
    }
    assert defaults == inputs
    other = [node["data"] for name, node in graphs["recommend"]["nodes"].items() if "]:graphInput " in name]
    assert all("defaultValue" not in data for data in other)  # graphs without saved inputs stay as they are
    assert project["data"]["metadata"]["title"].endswith("(demo: albert, 2025-05)")
    assert project["data"]["metadata"]["id"].endswith("_demo")


def test_each_call_saves_the_inputs_of_its_first_attempt(tmp_path, monkeypatch):
    calls = []

    def fake_run_graph(graph, inputs, project_file):
        calls.append(inputs)
        return {"answer": {"value": 1}, "usage": {"total_tokens": 10}}

    monkeypatch.setattr(checked_call.rivet, "run_graph", fake_run_graph)
    passes = lambda answer: (answer, [Check("ok", True, "")])  # noqa: E731
    no_feedback = lambda previous, failures: ""  # noqa: E731
    cache = tmp_path / "step_llm.json"

    call_with_checks("write_letter", {"brief": "x"}, "answer", passes, no_feedback, cache)
    call_with_checks("write_letter", {"brief": "x"}, "answer", passes, no_feedback, cache)  # cached

    assert len(calls) == 1
    saved = json.loads(graph_inputs_file(tmp_path, "write_letter").read_text(encoding="utf-8"))
    assert saved == {"brief": "x", "feedback": ""} == calls[0]
