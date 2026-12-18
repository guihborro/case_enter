"""Put the letter together: code's fixed parts around the paragraphs the LLM wrote.

The result is a list of blocks (date, greeting, heading, paragraph, table,
signoff, notes, legal) that the PDF template renders, and the same letter as
plain text, which is what letter_checks.py validates: the checks see every
word the client will read, not only the LLM's part.
"""

from datetime import date

from src import format_br as br
from src.letter.letter_schema import Letter
from src.letter.names import bond_rate, short_name
from src.research.macro_schema import MacroView


def move_rows(plan: dict) -> list[list[str]]:
    """The table of moves: what, which asset, how much, share of the month's purchases."""
    rows = []
    for m in plan["moves"]:
        action = "Reduzir" if m["action"] == "reduce" else "Aplicar"
        share = f"{m['share_pct']}% das aplicações" if m["share_pct"] else ""
        asset = short_name(m["asset"])
        if m.get("product"):  # a specific bond: its rate on the letter's date, as in the facts
            asset += f" ({bond_rate(m['product'])})"
        rows.append([action, asset, br.brl(m["amount_brl"]), share])
    return rows


def data_notes(metrics: dict, macro: MacroView | None, hidden: set[str], plan: dict | None = None) -> str:
    """How the numbers were made, in one short paragraph."""
    window = metrics["window"]
    start, end = (br.day(date.fromisoformat(window[k])) for k in ("start", "end"))
    missing = [
        short_name(x["name"]) for x in metrics["month"]["all_with_data"]["without_return"] if x["name"] not in hidden
    ]
    text = (
        f"Como calculamos: o mês vai de {start} a {end}. Ações pelo fechamento diário na B3 e fundos pela "
        "cota diária publicada na CVM, aplicados ao valor do extrato; CDI e IPCA do Banco Central; "
        "Ibovespa pelo fechamento diário."
    )
    for p in metrics["positions"]:
        if p.get("fidc_report") and p["name"] not in hidden:
            fidc_start, fidc_end = (br.day(date.fromisoformat(p["fidc_report"][k])) for k in ("start", "end"))
            text += (
                f" {short_name(p['name'])} só divulga o rendimento uma vez por mês, no informe da CVM: "
                f"entra o de {fidc_start} a {fidc_end}, no lugar deste mês."
            )
    if missing:
        names = ", ".join(missing)  # a name may end in a period ("S.A."): never write two
        text += f" Sem cota ou preço diário público, ficaram fora do rendimento do mês: {names}"
        text += "" if names.endswith(".") else "."
    bonds = [m["product"] for m in (plan or {}).get("moves", []) if m.get("product")]
    if bonds:
        rate_day = br.day(date.fromisoformat(bonds[0]["rate_date"]))
        text += f" Taxas dos títulos públicos: Tesouro Direto em {rate_day}, e podem mudar até a aplicação."
    if macro is not None:
        text += (
            " Cenário: relatório Brasil Macro Mensal da XP de "
            f"{br.day(date.fromisoformat(macro.report_date))}, "
            "o mais recente publicado até a data desta carta."
        )
    return text


def compose(
    letter: Letter,
    config: dict,
    first_name: str,
    advisor_name: str,
    reference_day: str,
    plan: dict,
    metrics: dict,
    macro: MacroView | None,
    hidden: set[str],
) -> list[dict]:
    """The letter as blocks, in reading order: code's fixed parts around the LLM's paragraphs."""
    headings = config["headings"]
    blocks = [
        {"type": "title", "text": config["title"]},
        {"type": "date", "text": reference_day},
        {"type": "greeting", "text": config["greeting"].format(first_name=first_name)},
        {"type": "heading", "text": headings["month"]},
        {"type": "paragraph", "text": letter.month},
        {"type": "heading", "text": headings["scenario"]},
        {"type": "paragraph", "text": letter.scenario},
        {"type": "heading", "text": headings["suggestions"]},
        {"type": "paragraph", "text": letter.suggestions},
    ]
    rows = move_rows(plan)
    if rows:
        blocks.append({"type": "table", "header": ["Sugestão", "Ativo", "Valor", ""], "rows": rows})
    if letter.talk_points.strip():
        blocks += [
            {"type": "heading", "text": headings["talk_points"]},
            {"type": "paragraph", "text": letter.talk_points},
        ]
    blocks += [
        {"type": "paragraph", "text": letter.closing},
        {"type": "signoff", "lines": [line.format(advisor_name=advisor_name) for line in config["signoff"]]},
        {"type": "notes", "text": data_notes(metrics, macro, hidden, plan)},
        {"type": "legal", "text": " ".join(config["legal_notice"].split())},
    ]
    return blocks


def plain_text(blocks: list[dict]) -> str:
    """The letter as the client reads it, one line per block (a table row is a line)."""
    lines = []
    for block in blocks:
        if block["type"] == "table":
            lines += [
                f"{a} {asset}: {value}" + (f" ({share})" if share else "") for a, asset, value, share in block["rows"]
            ]
        elif block["type"] == "signoff":
            lines += block["lines"]
        else:
            lines.append(block["text"])
    return "\n".join(lines)
