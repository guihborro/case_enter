"""One check on an LLM answer: what was checked, whether it passed, and the detail."""

from dataclasses import asdict, dataclass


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
