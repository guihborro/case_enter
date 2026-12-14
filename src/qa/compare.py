"""Compare an extracted statement with the hand-made golden file, field by field.

Used to measure the extraction (prompt and model) against a known right answer.
"""

SECTIONS = {"stocks": "ticker", "funds": "name", "fixed_income": "name"}


def _same(a, b) -> bool:
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(a - b) < 1e-9
    return a == b


def _compare_dicts(label: str, expected: dict, actual: dict) -> list[str]:
    return [f"{label}{field}: expected {value!r}, got {actual.get(field)!r}"
            for field, value in expected.items() if not _same(actual.get(field), value)]


def differences(expected: dict, actual: dict) -> list[str]:
    diffs = []
    scalars = {k: v for k, v in expected.items() if not isinstance(v, (dict, list))}
    diffs += _compare_dicts("", scalars, actual)

    for section, id_field in SECTIONS.items():
        total_field = f"{section}_total"
        if expected.get(total_field) is not None:
            diffs += _compare_dicts(f"{total_field}.", expected[total_field], actual.get(total_field) or {})

        got = {row[id_field]: row for row in actual.get(section, [])}
        want = {row[id_field]: row for row in expected.get(section, [])}
        for name, row in want.items():
            if name not in got:
                diffs.append(f"{section} {name!r}: missing")
            else:
                diffs += _compare_dicts(f"{name}.", row, got[name])
        diffs += [f"{section} {name!r}: not expected" for name in got.keys() - want.keys()]
    return diffs


def field_count(statement: dict) -> int:
    count = 0
    for value in statement.values():
        if isinstance(value, dict):
            count += len(value)
        elif isinstance(value, list):
            count += sum(len(row) for row in value)
        else:
            count += 1
    return count
