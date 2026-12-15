"""The pattern every LLM step follows: call, check in code, one correction, stop.

1. Run the step's Rivet graph.
2. Check the answer in code; each step brings its own checks.
3. If a check fails, run the graph once more with 'feedback': the previous
   answer and the failed checks. The new answer goes through every check again,
   so it cannot pass by fixing one value and breaking another.
4. If it still fails, the step stops the run and saves the failures:
   no letter is better than a wrong letter.

The answer is cached in a JSON file, with every attempt's tokens and failed
checks, and reused while the step's inputs and its own Rivet graph stay the
same. Reruns are free and give the same result; --refresh forces a new call.
"""

import hashlib
import json
from datetime import datetime
from pathlib import Path
from typing import Callable

from src.llm import rivet
from src.qa.check import Check, failed

MAX_ATTEMPTS = 2


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def write_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _tokens(usage: dict | None) -> dict:
    # Only token counts are kept. Rivet's cost fields are not reliable: with gpt-4.1
    # they came out 1000x too small, and an overridden model is priced as the base one.
    usage = usage or {}
    return {k: usage.get(k) for k in ("prompt_tokens", "completion_tokens", "total_tokens")}


def call_with_checks(graph: str, inputs: dict, output: str,
                     check: Callable[[dict], tuple[object, list[Check]]],
                     feedback: Callable[[dict | None, list[Check]], str],
                     cache_file: Path, refresh: bool = False,
                     project_file: Path = rivet.PROJECT_FILE) -> tuple[dict, object, list[Check]]:
    """Run `graph` until its `output` passes `check`, at most MAX_ATTEMPTS times.

    check(answer) -> (parsed answer or None, checks)
    feedback(previous answer, failed checks) -> text for the graph's 'feedback' input
    Returns (record saved in the cache, parsed answer, checks of the last answer).
    """
    key = {"inputs_sha256": sha256(json.dumps(inputs, sort_keys=True, ensure_ascii=False)),
           "rivet_graph_sha256": rivet.graph_sha256(graph, project_file)}
    if cache_file.exists() and not refresh:
        cached = json.loads(cache_file.read_text(encoding="utf-8"))
        if cached.get("cache_key") == key:
            parsed, checks = check(cached["answer"])
            return cached, parsed, checks

    attempts, answer, failures = [], None, []
    for number in range(1, MAX_ATTEMPTS + 1):
        outputs = rivet.run_graph(graph, {**inputs, "feedback": feedback(answer, failures)},
                                  project_file=project_file)
        answer = outputs[output]
        parsed, checks = check(answer)
        failures = failed(checks)
        attempts.append({"attempt": number, "tokens": _tokens(outputs.get("usage")),
                         "failed_checks": [c.as_dict() for c in failures]})
        if not failures:
            break

    record = {"cache_key": key, "graph": graph, "created_at": datetime.now().isoformat(timespec="seconds"),
              "attempts": attempts, "answer": answer}
    write_json(cache_file, record)
    return record, parsed, checks
