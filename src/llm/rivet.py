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

ROOT = Path(__file__).resolve().parents[2]
PROJECT_FILE = ROOT / "rivet" / "monthly_letter.rivet-project"
RUNNER = ROOT / "rivet" / "run_graph.mjs"


class RivetError(RuntimeError):
    pass


def _as_rivet_value(value):
    # Rivet infers strings, numbers and booleans; an object must say its type.
    if isinstance(value, dict):
        return {"type": "object", "value": value}
    return value


def _graphs(project_file: Path) -> dict:
    return yaml.safe_load(project_file.read_text(encoding="utf-8"))["data"]["graphs"]


def graph_sha256(graph: str, project_file: Path = PROJECT_FILE) -> str:
    """Fingerprint of one graph (prompts, model, settings).

    A step's cached LLM answer is reused while its own graph is unchanged, so
    editing the prompt of one step does not throw away the answers of the others.
    """
    content = json.dumps(_graphs(project_file)[graph], sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def project_with_model(graph: str, model: str, folder: Path, project_file: Path = PROJECT_FILE) -> Path:
    """Copy of the project where only the model of one graph's Chat node changes (for evaluations)."""
    project = yaml.safe_load(project_file.read_text(encoding="utf-8"))
    chats = [node for name, node in project["data"]["graphs"][graph]["nodes"].items() if "]:chat " in name]
    assert len(chats) == 1, f"expected one Chat node in {graph}"
    chats[0]["data"]["overrideModel"] = model
    path = folder / f"{graph}_{model}.rivet-project"
    path.write_text(yaml.safe_dump(project, sort_keys=False, allow_unicode=True), encoding="utf-8")
    return path


def run_graph(graph: str, inputs: dict, project_file: Path = PROJECT_FILE, timeout_seconds: int = 600) -> dict:
    """Run one graph and return its outputs. project_file is changed only by evaluations."""
    load_dotenv(ROOT / ".env")
    if not os.environ.get("OPENAI_API_KEY"):
        raise RivetError("OPENAI_API_KEY is not set: copy .env.example to .env and add the key")

    node = shutil.which("node")
    if node is None:
        raise RivetError("Node.js was not found in PATH")

    payload = json.dumps({name: _as_rivet_value(value) for name, value in inputs.items()})
    result = subprocess.run(
        [node, str(RUNNER), graph, str(project_file)],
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
