"""Run a graph of the Rivet project from Python.

Every LLM step lives in rivet/monthly_letter.rivet-project, where its prompt,
model and inputs/outputs can be seen and edited in the Rivet app. This module runs
one graph through Node.js (rivet/run_graph.mjs, which uses @ironclad/rivet-node)
and returns the graph outputs as plain Python values.
"""

import json
import os
import shutil
import subprocess
from pathlib import Path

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
