"""The shared LLM-step pattern and the Rivet project copies, without calling a model."""

import json
from pathlib import Path

import yaml

from src.llm import checked_call, rivet
from src.llm.checked_call import call_with_checks, graph_inputs_file
from src.qa.check import Check

# Each step's model was chosen by measurement (docs/pipeline.md) and is written in the
# project file. Nothing at run time may change it: no model or temperature input, no
# override. Only the eval scripts try other models, on a copy (rivet.project_with_model).
LOCKED = {
    "model": "gpt-4.1",
    "overrideModel": "",
    "temperature": 0,
    "useModelInput": False,
    "useTemperatureInput": False,
}
GRAPHS = {"extract_statement", "read_macro_view", "recommend", "write_letter", "judge_letter"}


def unlocked_settings(project_file: Path) -> list[str]:
    """Every graph whose model call is not exactly LOCKED, as 'graph: what differs'."""
    graphs = yaml.safe_load(project_file.read_text(encoding="utf-8"))["data"]["graphs"]
    found = []
    for graph, content in sorted(graphs.items()):
        chats = [node["data"] for name, node in content["nodes"].items() if "]:chat " in name]
        if len(chats) != 1:
            found.append(f"{graph}: {len(chats)} Chat nodes, expected one model call")
            continue
        found += [
            f"{graph}: {key}={chats[0].get(key)!r}" for key, value in LOCKED.items() if chats[0].get(key) != value
        ]
    return found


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


def test_every_graph_runs_gpt41_at_temperature_0_and_a_run_cannot_change_it():
    graphs = yaml.safe_load(rivet.PROJECT_FILE.read_text(encoding="utf-8"))["data"]["graphs"]
    assert set(graphs) == GRAPHS
    assert unlocked_settings(rivet.PROJECT_FILE) == []


def test_trying_another_model_changes_only_a_copy_and_the_check_sees_it(tmp_path):
    before = rivet.PROJECT_FILE.read_bytes()
    copy = rivet.project_with_model("write_letter", "gpt-4.1-mini", tmp_path)
    assert rivet.PROJECT_FILE.read_bytes() == before
    assert unlocked_settings(copy) == ["write_letter: overrideModel='gpt-4.1-mini'"]


def test_a_gpt5_copy_goes_to_the_us_host_without_temperature_or_max_tokens(tmp_path):
    copy = rivet.project_with_model("judge_letter", "gpt-5.4-mini", tmp_path)
    graph = yaml.safe_load(copy.read_text(encoding="utf-8"))["data"]["graphs"]["judge_letter"]
    chat = next(n["data"] for name, n in graph["nodes"].items() if "]:chat " in name)
    assert chat["endpoint"] == rivet.GPT5_ENDPOINT and chat["useTopP"] is True
    assert "maxTokens" not in chat and "top_p" not in chat
