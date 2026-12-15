"""Find the numbers written in a text, in Brazilian (1.234,56) or US (1,234.56) style.

Used to prove that a number came from a document: the statement extraction now,
and the letter validation later ("every number in the letter exists in the data").
"""

import re
from collections import Counter

# A run of digits that may contain dots and commas, e.g. 386,858.82 / 83.267,36 / 1642
_NUMBER_TOKEN = re.compile(r"\d(?:[\d.,]*\d)?")


def readings(token: str) -> set[float]:
    """Every plausible value of a number token.

    '29,05' -> {29.05}; '386,858.82' -> {386858.82}; '1,642' -> {1.642, 1642.0}.
    Ambiguous tokens keep both readings: this is a membership test, so being
    slightly permissive is safer than rejecting a number that is really there.
    """
    if "," in token and "." in token:
        decimal = "," if token.rfind(",") > token.rfind(".") else "."
        thousands = "." if decimal == "," else ","
        return {float(token.replace(thousands, "").replace(decimal, "."))}

    for separator in (",", "."):
        if separator in token:
            values = set()
            parts = token.split(separator)
            if len(parts) == 2:  # separator as decimal point
                values.add(float(token.replace(separator, ".")))
            if all(len(part) == 3 for part in parts[1:]):  # separator as thousands
                values.add(float(token.replace(separator, "")))
            return values

    return {float(token)}


def key(value: float) -> float:
    """How a value is compared: sign ignored, rounded to 6 decimals."""
    return round(abs(value), 6)


def number_counts(text: str) -> Counter:
    """How many times each value is written in the text."""
    counts = Counter()
    for token in _NUMBER_TOKEN.findall(text):
        counts.update({key(value) for value in readings(token)})
    return counts


def numbers_in_text(text: str) -> set[float]:
    """All values that appear written in the text."""
    return set(number_counts(text))


def appears_in(value: float, numbers: set[float]) -> bool:
    """True if the value (ignoring its sign) is written in the text."""
    return key(value) in numbers


def numbers_not_in(text: str, numbers: set[float]) -> list[str]:
    """Numbers written in `text` that are not in `numbers` (none of their readings is)."""
    return [
        token
        for token in _NUMBER_TOKEN.findall(text)
        if not any(appears_in(value, numbers) for value in readings(token))
    ]
