"""One check on an LLM answer: what was checked, whether it passed, and the detail."""

from dataclasses import asdict, dataclass


@dataclass
class Check:
    name: str
    passed: bool
    detail: str

    def as_dict(self) -> dict:
        return asdict(self)


def failed(checks: list[Check]) -> list[Check]:
    return [c for c in checks if not c.passed]
