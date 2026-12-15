"""Reading and writing the files of the pipeline: JSON, CSV, YAML and text fingerprints.

One place for encodings and formatting, so every step writes files the same way
(UTF-8, readable indentation, accents kept as they are).
"""

import csv
import hashlib
import json
from pathlib import Path

import yaml


def read_json(path: Path) -> dict:
    """Load a JSON file written by the pipeline."""
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data: dict | list) -> None:
    """Write a JSON file a person can read: indented, with accents as they are."""
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def read_csv(path: Path, encoding: str = "utf-8") -> list[dict]:
    """Rows of a CSV file with a header line, as dictionaries."""
    with path.open(encoding=encoding, newline="") as f:
        return list(csv.DictReader(f))


def read_yaml(path: Path) -> dict:
    """Load a YAML file (configuration)."""
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def sha256(text: str) -> str:
    """Fingerprint of a text, to tell whether an input changed since the last run."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()
