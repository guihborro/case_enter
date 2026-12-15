"""The month a letter looks at: from the same day one month earlier to the letter's date."""

from dataclasses import dataclass
from datetime import date


@dataclass
class Window:
    """First and last day of the month analyzed (both included)."""

    start: date
    end: date


def month_window(reference: date) -> Window:
    """Same day one month earlier, up to the reference date.

    Assumption: the case price file does not say when its "last month price" is
    from, so we take exactly one month back. 31 March goes back to the last day
    of February.
    """
    year, month = (reference.year, reference.month - 1) if reference.month > 1 else (reference.year - 1, 12)
    day = reference.day
    while True:
        try:
            return Window(date(year, month, day), reference)
        except ValueError:  # e.g. 31 March -> 28 or 29 February
            day -= 1
