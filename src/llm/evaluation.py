"""What every evaluation script shares (scripts/eval_*.py): run a step N times per model, count, save.

An evaluation runs one LLM step exactly as the pipeline does (first attempt
and, if a check fails, one correction) on a copy of the Rivet project where
only that graph's model changes. Each script brings its own question (does the
answer match the golden file? how many different plans?); this module runs the
jobs in parallel, times them, counts first-try and accepted answers, and saves
every answer to output/eval/ for reading.
"""

import argparse
import tempfile
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from src.files import write_json
from src.llm import rivet
from src.paths import OUTPUT_DIR

DEFAULT_MODELS = ["gpt-4.1", "gpt-4.1-mini"]
PARALLEL_RUNS = 5

# (Rivet project with the model swapped, cache file) -> the step's own fields,
# which must include "attempts" (from the cache record) and "accepted".
OneRun = Callable[[Path, Path], dict]


@dataclass
class ModelStats:
    """The summary line of one model."""

    runs: int
    first_try: int  # passed every check on the first attempt
    accepted: int  # passed every check after at most two attempts
    tokens_per_run: float
    seconds_per_run: float
    errors: int  # runs that did not finish (API or Rivet error)


def parse_args(description: str, scenarios: list[str] | None = None) -> argparse.Namespace:
    """--models and --runs, the same for every evaluation script; --scenarios for a script that has them."""
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--models", nargs="+", default=DEFAULT_MODELS)
    parser.add_argument("--runs", type=int, default=5)
    if scenarios:
        parser.add_argument("--scenarios", nargs="+", choices=scenarios, default=scenarios)
    return parser.parse_args()


def _timed(model: str, one_run: OneRun, project: Path, cache_file: Path) -> dict:
    """One run of one model, with its time; an API or Rivet error is recorded, not raised."""
    started = time.perf_counter()
    try:
        result = one_run(project, cache_file)
    except rivet.RivetError as error:
        return {"model": model, "error": str(error)[-300:]}
    return {"model": model, "seconds": round(time.perf_counter() - started, 1), **result}


def run_models(graph: str, models: list[str], runs: int, one_run: OneRun) -> list[dict]:
    """Run `one_run` `runs` times per model, in parallel, each with a fresh cache (so the LLM is called)."""
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        jobs = [
            (m, rivet.project_with_model(graph, m, folder), folder / f"{m}_{i}.json")
            for m in models
            for i in range(runs)
        ]
        with ThreadPoolExecutor(max_workers=PARALLEL_RUNS) as pool:
            return list(pool.map(lambda job: _timed(job[0], one_run, job[1], job[2]), jobs))


def finished_runs(results: list[dict], model: str) -> list[dict]:
    """The runs of one model that finished (no API or Rivet error)."""
    return [r for r in results if r["model"] == model and "error" not in r]


def model_stats(results: list[dict], model: str) -> ModelStats:
    """First-try and accepted counts, tokens and time per run, for one model."""
    runs = finished_runs(results, model)
    n = len(runs) or 1
    return ModelStats(
        runs=len(runs),
        first_try=sum(1 for r in runs if not r["attempts"][0]["failed_checks"]),
        accepted=sum(1 for r in runs if r["accepted"]),
        tokens_per_run=sum(a["tokens"]["total_tokens"] or 0 for r in runs for a in r["attempts"]) / n,
        seconds_per_run=sum(r["seconds"] for r in runs) / n,
        errors=sum(1 for r in results if r["model"] == model and "error" in r),
    )


def summary_line(model: str, s: ModelStats, extra: str = "") -> str:
    """'gpt-4.1   5/5   5/5   <extra>   6657   7.5' under the header from header_line()."""
    errors = f"  ({s.errors} errors)" if s.errors else ""
    return (
        f"{model:<14}{s.first_try:>6}/{s.runs:<3}{s.accepted:>6}/{s.runs:<3}{extra}"
        f"{s.tokens_per_run:>12.0f}{s.seconds_per_run:>7.1f}{errors}"
    )


def header_line(extra: str = "") -> str:
    """Column titles matching summary_line()."""
    return f"{'model':<14}{'first try':>10}{'accepted':>10}{extra}{'tokens/run':>12}{'s/run':>7}"


def save_details(name: str, results: list[dict]) -> Path:
    """Every run's answer and attempts, in output/eval/<name>_<timestamp>.json."""
    out = OUTPUT_DIR / "eval" / f"{name}_{datetime.now():%Y%m%d_%H%M%S}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    write_json(out, results)
    return out
