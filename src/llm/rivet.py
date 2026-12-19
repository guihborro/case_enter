"""Run a graph of the Rivet project from Python.

Every LLM step lives in rivet/monthly_letter.rivet-project, where its prompt,
model and inputs/outputs can be seen and edited in the Rivet app. This module runs
one graph through Node.js (rivet/run_graph.mjs, which uses @ironclad/rivet-node)
and returns the graph outputs as plain Python values.
"""

import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path

import yaml
from dotenv import load_dotenv

from src.paths import ENV_FILE, RIVET_PROJECT, RIVET_RUNNER, ROOT

PROJECT_FILE = RIVET_PROJECT


class RivetError(RuntimeError):
    """A graph could not run: no API key, no Node.js, or an error inside Rivet."""


def _as_rivet_value(value: object) -> object:
    """Rivet infers strings, numbers and booleans; an object must say its type."""
    if isinstance(value, dict):
        return {"type": "object", "value": value}
    return value


def _graphs(project_file: Path) -> dict:
    """Every graph of a Rivet project file, by name."""
    return yaml.safe_load(project_file.read_text(encoding="utf-8"))["data"]["graphs"]


def graph_sha256(graph: str, project_file: Path = PROJECT_FILE) -> str:
    """Fingerprint of one graph (prompts, model, settings).

    A step's cached LLM answer is reused while its own graph is unchanged, so
    editing the prompt of one step does not throw away the answers of the others.
    """
    content = json.dumps(_graphs(project_file)[graph], sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


# The gpt-5.x models, through Rivet 1.25, need two changes, found on 18/12/2026 when the judge
# was measured with gpt-5.4-mini. The API answered "incorrect regional hostname, make your
# request to us.api.openai.com" for this key's project, so the Chat node points there. And
# Rivet 1.25 treats only o1/o3/o4 as reasoning models: for any other it sends temperature
# and max_tokens, which gpt-5.x refuses. Without a max token count and with top_p left
# unset, Rivet sends neither: the model runs with its defaults.
GPT5_ENDPOINT = "https://us.api.openai.com/v1/chat/completions"


def project_with_model(graph: str, model: str, folder: Path, project_file: Path = PROJECT_FILE) -> Path:
    """Copy of the project where only the model of one graph's Chat node changes (for evaluations)."""
    project = yaml.safe_load(project_file.read_text(encoding="utf-8"))
    chats = [node for name, node in project["data"]["graphs"][graph]["nodes"].items() if "]:chat " in name]
    assert len(chats) == 1, f"expected one Chat node in {graph}"
    chats[0]["data"]["overrideModel"] = model
    if model.startswith("gpt-5"):
        chats[0]["data"].update({"endpoint": GPT5_ENDPOINT, "useTopP": True})
        for unsupported in ("top_p", "maxTokens"):
            chats[0]["data"].pop(unsupported, None)
    path = folder / f"{graph}_{model}.rivet-project"
    path.write_text(yaml.safe_dump(project, sort_keys=False, allow_unicode=True), encoding="utf-8")
    return path


def project_with_inputs(
    inputs_by_graph: dict[str, dict], path: Path, label: str, project_file: Path = PROJECT_FILE
) -> Path:
    """Copy of the project whose Graph Input nodes default to one run's inputs, so the Rivet app can run it.

    In the app, Run gives each Graph Input node its Default Value. The project
    itself has none, because Python passes the inputs; this copy fills them in.

    Args:
        inputs_by_graph: graph name -> the inputs it received (graph_inputs/<graph>.json).
        path: where to write the copy.
        label: added to the project title in the app, e.g. "albert, 2025-05".
        project_file: the project to copy.
    """
    project = yaml.safe_load(project_file.read_text(encoding="utf-8"))
    for graph, inputs in inputs_by_graph.items():
        for name, node in project["data"]["graphs"][graph]["nodes"].items():
            if "]:graphInput " in name:
                node["data"]["defaultValue"] = inputs[node["data"]["id"]]
    project["data"]["metadata"]["title"] += f" (demo: {label})"
    project["data"]["metadata"]["id"] += "_demo"  # the app tells open projects apart by id
    path.write_text(yaml.safe_dump(project, sort_keys=False, allow_unicode=True), encoding="utf-8")
    return path


def run_graph(graph: str, inputs: dict, project_file: Path = PROJECT_FILE, timeout_seconds: int = 600) -> dict:
    """Run one graph and return its outputs as plain Python values.

    Args:
        graph: name of the graph in the project.
        inputs: one value per Graph Input node of the graph.
        project_file: the Rivet project; another file only in evaluations.
        timeout_seconds: how long to wait for the graph.

    Raises:
        RivetError: no API key, no Node.js, or the graph failed.
    """
    load_dotenv(ENV_FILE)
    if not os.environ.get("OPENAI_API_KEY"):
        raise RivetError("OPENAI_API_KEY is not set: copy .env.example to .env and add the key")

    node = shutil.which("node")
    if node is None:
        raise RivetError("Node.js was not found in PATH")

    payload = json.dumps({name: _as_rivet_value(value) for name, value in inputs.items()})
    result = subprocess.run(
        [node, str(RIVET_RUNNER), graph, str(project_file)],
        input=payload,
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=ROOT,
        timeout=timeout_seconds,
    )
    if result.returncode != 0:
        raise RivetError(f"Rivet graph '{graph}' failed:\n{result.stderr.strip()}")
    return json.loads(result.stdout)
