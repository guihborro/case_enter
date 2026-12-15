"""Text comparison used by the checks: the same words, forgiving only layout and accents.

Two rules, used for different questions:
  - normalize(): is this quote the same text? Spacing, case and straight or
    curly quotes are forgiven; nothing else.
  - plain(): does this sentence mention this word? Case and accents are also
    forgiven ("Ibiúna" mentions "ibiuna").
"""

import unicodedata

_TYPOGRAPHY = str.maketrans({"“": '"', "”": '"', "‘": "'", "’": "'", "–": "-", "—": "-", " ": " "})


def normalize(text: str) -> str:
    """Compare quotes the way a reader would: same words, any spacing, any case,
    straight or curly quotes. Nothing else is forgiven."""
    return " ".join(text.translate(_TYPOGRAPHY).split()).casefold()


def plain(text: str) -> str:
    """Lower case without accents, so 'Ibiúna' and 'ibiuna' match."""
    decomposed = unicodedata.normalize("NFD", text.casefold())
    return "".join(c for c in decomposed if unicodedata.category(c) != "Mn")
