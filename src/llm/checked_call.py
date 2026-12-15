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

A step module (statement, macro view, plan, letter) only brings what is its
own: the graph's inputs, the checks, and the advice for a second attempt.
"""

import json
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from src.files import sha256, write_json
from src.llm import rivet
from src.qa.check import Check, failed

MAX_ATTEMPTS = 2

CheckAnswer = Callable[[dict], tuple[object, list[Check]]]
Feedback = Callable[[dict | None, list[Check]], str]


class StepRejected(Exception):
    """An LLM answer failed its checks twice; the run stops.

    Attributes:
        failures: the checks the last answer failed.
        report: the file with the failed checks and the rejected answer.
    """

    step = "step"

    def __init__(self, failures: list[Check], report: Path) -> None:
        self.failures = failures
        self.report = report
        super().__init__(f"{len(failures)} {self.step} check(s) failed; see {report}")


def retry_feedback(previous: dict | None, failures: list[Check], what: str, advice: str) -> str:
    """What the model reads on a second attempt: its last answer, the checks it failed, how to fix them.

    Without its last answer the model starts over and may slip somewhere else;
    with it, it only has to fix what the checks point to.

    Args:
        previous: the answer that failed (None on the first attempt).
        failures: the failed checks; empty on the first attempt, which gets no feedback.
        what: the name of the answer in the prompt, e.g. "plan" or "letter".
        advice: the step's own advice on how to fix a failure.
    """
    if not failures:
        return ""
    lines = "\n".join(f"- {c.name}: {c.detail}" for c in failures)
    return (
        f"\nYour previous {what} failed the checks below. {advice} Return the full {what}.\n"
        f"Failed checks:\n{lines}\n"
        f"<previous_{what}>\n{json.dumps(previous, ensure_ascii=False)}\n</previous_{what}>\n"
    )


def _tokens(usage: dict | None) -> dict:
    """Token counts of one call.

    Only tokens are kept. Rivet's cost fields are not reliable: with gpt-4.1
    they came out 1000x too small, and an overridden model is priced as the base one.
    """
    usage = usage or {}
    return {k: usage.get(k) for k in ("prompt_tokens", "completion_tokens", "total_tokens")}


def call_with_checks(
    graph: str,
    inputs: dict,
    output: str,
    check: CheckAnswer,
    feedback: Feedback,
    cache_file: Path,
    refresh: bool = False,
    project_file: Path = rivet.PROJECT_FILE,
) -> tuple[dict, object, list[Check]]:
    """Run `graph` until its `output` passes `check`, at most MAX_ATTEMPTS times.

    Args:
        graph: name of the Rivet graph.
        inputs: the graph's inputs, except 'feedback', which this function adds.
        output: name of the graph output that holds the answer.
        check: answer -> (parsed answer or None, checks).
        feedback: (previous answer, failed checks) -> text for the 'feedback' input.
        cache_file: where the answer and every attempt are saved.
        refresh: ask the model again even if the cache matches.
        project_file: another Rivet project, only in evaluations (to change the model).

    Returns:
        (record saved in the cache, parsed answer, checks of the last answer).
    """
    key = {
        "inputs_sha256": sha256(json.dumps(inputs, sort_keys=True, ensure_ascii=False)),
        "rivet_graph_sha256": rivet.graph_sha256(graph, project_file),
    }
    if cache_file.exists() and not refresh:
        cached = json.loads(cache_file.read_text(encoding="utf-8"))
        if cached.get("cache_key") == key:
            parsed, checks = check(cached["answer"])
            return cached, parsed, checks

    attempts, answer, failures = [], None, []
    for number in range(1, MAX_ATTEMPTS + 1):
        outputs = rivet.run_graph(graph, {**inputs, "feedback": feedback(answer, failures)}, project_file=project_file)
        answer = outputs[output]
        parsed, checks = check(answer)
        failures = failed(checks)
        attempts.append(
            {
                "attempt": number,
                "tokens": _tokens(outputs.get("usage")),
                "failed_checks": [c.as_dict() for c in failures],
            }
        )
        if not failures:
            break

    record = {
        "cache_key": key,
        "graph": graph,
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "attempts": attempts,
        "answer": answer,
    }
    write_json(cache_file, record)
    return record, parsed, checks


def llm_summary(record: dict) -> dict:
    """What a step's output file records about its LLM call: graph, when, and every attempt."""
    return {"graph": record["graph"], "created_at": record["created_at"], "attempts": record["attempts"]}


def save_step_result(
    out_file: Path, result: dict, checks: list[Check], rejection: dict, error: type[StepRejected]
) -> Path:
    """Write the step's result, or its rejection and stop the run. Never both.

    On rejection, an older result is deleted so it cannot be taken for the
    current one, and the failed checks go to <name>_rejected.json.

    Args:
        out_file: the step's result file, e.g. recommendations.json.
        result: what to write when every check passed.
        checks: the checks of the last answer.
        rejection: what to write when a check failed (the failed checks are added).
        error: the step's exception, raised on rejection.

    Returns:
        out_file, once written.
    """
    rejected_file = out_file.with_name(f"{out_file.stem}_rejected.json")
    failures = failed(checks)
    if failures:
        out_file.unlink(missing_ok=True)
        write_json(rejected_file, {"failed_checks": [c.as_dict() for c in failures], **rejection})
        raise error(failures, rejected_file)
    rejected_file.unlink(missing_ok=True)
    write_json(out_file, result)
    return out_file
