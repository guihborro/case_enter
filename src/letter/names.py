"""How the letter names an asset, and which words count as naming it in a sentence.

The statement names funds in full ("Riza Lotus Plus Advisory FIC FIRF REF DI
CP"); the client reads the short name ("Riza Lotus Plus"). The checks need the
other direction: the words that, found in a sentence, show it talks about that
asset (its anchors).
"""

# Words that start the legal part of a fund's name: the short name ends before them.
# FIF is the name funds take under CVM Resolution 175 ("Opportunity Capital FIF Ações").
FUND_WORDS = {"ADVISORY", "FIC", "FIM", "FIA", "FIRF", "FIF", "FI", "-"}


def short_name(name: str) -> str:
    """'Riza Lotus Plus Advisory FIC FIRF REF DI CP' -> 'Riza Lotus Plus'; tickers stay as they are."""
    words = []
    for word in name.split():
        if word.upper() in FUND_WORDS:
            break
        words.append(word)
    return " ".join(words) or name


def bond_rate(product: dict) -> str:
    """How the letter writes a bond's rate: 'IPCA + 7,47% ao ano', 'Selic + 0,12% ao ano'."""
    rate = f"{product['buy_rate_pct']:.2f}".replace(".", ",") + "% ao ano"
    return f"{product['rate_index']} + {rate}" if product.get("rate_index") else rate


def anchors_for(name: str, master_row: dict | None = None) -> list[str]:
    """Words that name an asset in a sentence.

    A stock: its ticker, and its current ticker if it changed (ARZZ3 -> AZZA3).
    A government bond: its short name. A specific CDB: its bank's code (C6).
    A fund: the first word of its short name (Riza, Brave, Ibiuna).
    """
    if master_row and master_row.get("kind") == "stock":
        current = master_row.get("current_ticker")
        return [name] + ([current] if current and current != name else [])
    short = short_name(name)
    if short.startswith("Tesouro"):
        return [short]
    if short.upper().startswith("CDB"):
        distinct = [w for w in name.split() if any(ch.isdigit() for ch in w) and "/" not in w]
        return distinct or ["CDB"]
    return [short.split()[0]]
