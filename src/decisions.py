"""The advisor's decisions for one letter: output/<client>/<YYYY-MM>/advisor.yaml.

The advisor does not edit the letter or the PDF. They read revisao.html, write
what they decided in advisor.yaml next to the letter, and run the same command
again; the cache reruns only the steps the decisions change. Every key is
optional:

    remove: [C3]                 # leave purchase C3 out of the plan (ids in revisao.html)
    keep: ["Brave I"]            # do not reduce this holding this month
    confirmed: [matured_bond]    # alerts already checked with the client (ids in revisao.html)
    note: "O Albert prefere explicações curtas."   # how to write for this client

Where each decision goes, and what still guards it:
  - remove and keep: step 4 leaves those candidates out, within the profile's
    limits (a reduction that fixes a cap or a band stays; a class below its
    band keeps a purchase); the LLM plans again among what is left (step 5)
    and every plan check runs again.
  - note: only the letter's LLM reads it (step 6), for wording; every letter
    check still runs, so a note cannot bring in a number or break a rule.
  - confirmed: only the letter's status changes (ready to send when no alert is
    left to confirm).
Free text never reaches the plan: remove and keep are ids and names that code
checks, and a decision that matches nothing stops the run instead of being ignored.
"""

from dataclasses import asdict, dataclass
from pathlib import Path

from src.files import read_yaml

FILE_NAME = "advisor.yaml"
LISTS = ("remove", "keep", "confirmed")
MAX_NOTE_CHARS = 300  # a preference in a sentence or two, not a second brief


class DecisionError(ValueError):
    """advisor.yaml is malformed, or a decision names something this letter does not have."""


@dataclass(frozen=True)
class Decisions:
    """What the advisor decided for this letter; empty when there is no advisor.yaml."""

    remove: tuple[str, ...] = ()
    keep: tuple[str, ...] = ()
    confirmed: tuple[str, ...] = ()
    note: str = ""

    def as_dict(self) -> dict:
        """The decisions as plain JSON-ready data, for the audit trail in letter.json."""
        return {k: list(v) if isinstance(v, tuple) else v for k, v in asdict(self).items()}

    def __bool__(self) -> bool:
        """True when the advisor decided anything: an empty file changes nothing."""
        return any((self.remove, self.keep, self.confirmed, self.note))


def _strings(data: dict, key: str) -> tuple[str, ...]:
    """A list of non-empty texts (ids or names), or a DecisionError saying what is wrong."""
    values = data.get(key) or []
    if not isinstance(values, list) or not all(isinstance(v, str) and v.strip() for v in values):
        raise DecisionError(f"{FILE_NAME}: '{key}' must be a list of names or ids, e.g. {key}: [C3]")
    return tuple(v.strip() for v in values)


def parse_decisions(data: object) -> Decisions:
    """Check the YAML content: known keys only, lists of texts, a short note."""
    if data is None:
        return Decisions()
    if not isinstance(data, dict):
        raise DecisionError(f"{FILE_NAME} must have keys, e.g. 'remove: [C3]'")
    unknown = sorted(set(data) - {*LISTS, "note"})
    if unknown:
        raise DecisionError(f"{FILE_NAME}: unknown keys {unknown}; use {[*LISTS, 'note']}")
    note = data.get("note") or ""
    if not isinstance(note, str):
        raise DecisionError(f"{FILE_NAME}: 'note' must be text")
    if len(note) > MAX_NOTE_CHARS:
        raise DecisionError(f"{FILE_NAME}: 'note' has {len(note)} characters; at most {MAX_NOTE_CHARS}")
    return Decisions(*(_strings(data, key) for key in LISTS), note=" ".join(note.split()))


def load_decisions(out_dir: Path) -> Decisions:
    """The advisor's decisions for the letter in out_dir (none if advisor.yaml does not exist)."""
    path = out_dir / FILE_NAME
    return parse_decisions(read_yaml(path)) if path.exists() else Decisions()


def unknown_names(asked: tuple[str, ...], known: list[str], key: str) -> None:
    """Stop if a decision names something this letter does not have (a typo must not be ignored)."""
    missing = [a for a in asked if a not in known]
    if missing:
        raise DecisionError(f"{FILE_NAME}: '{key}' has {missing}, which this letter does not have; use one of {known}")
