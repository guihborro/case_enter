"""Checks on a step's output, and what happens when one fails: the run stops.

Every step that produces something the client will read (the LLM steps and
the PDF) is judged by a list of Checks. If any fails, the step writes why to
<name>_rejected.json and raises ChecksFailed: no letter is better than a
wrong letter.
"""

from dataclasses import asdict, dataclass
from pathlib import Path

from src.files import write_json


@dataclass
class Check:
    """One check on an answer: what was checked, whether it passed, and what was found."""

    name: str
    passed: bool
    detail: str

    def as_dict(self) -> dict:
        """The check as plain JSON-ready data."""
        return asdict(self)


def failed(checks: list[Check]) -> list[Check]:
    """The checks that did not pass."""
    return [c for c in checks if not c.passed]


class ChecksFailed(Exception):
    """A step's output failed its checks; the run stops.

    Attributes:
        failures: the checks that failed.
        report: the file with the failed checks and the rejected output.
    """

    step = "step"

    def __init__(self, failures: list[Check], report: Path) -> None:
        """Keep the failed checks and the file that reports them."""
        self.failures = failures
        self.report = report
        super().__init__(f"{len(failures)} {self.step} check(s) failed; see {report}")


def save_step_result(
    out_file: Path, result: dict, checks: list[Check], rejection: dict, error: type[ChecksFailed]
) -> Path:
    """Write the step's result, or its rejection and stop the run. Never both.

    On rejection, an older result is deleted so it cannot be taken for the
    current one, and the failed checks go to <name>_rejected.json.

    Args:
        out_file: the step's result file, e.g. recommendations.json.
        result: what to write when every check passed.
        checks: the checks of the output.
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
