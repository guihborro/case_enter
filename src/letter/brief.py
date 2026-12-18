"""Step 6, the LLM's input: what the model needs to write each part of the letter, and nothing more.

The brief holds the fact sheet (facts.py), the month per asset, the macro view
with what each theme means for this portfolio (config/research_mapping.yaml),
the plan, and the holdings to talk about. Least data: no client name, account
or statement, and no asset the advisor must confirm first.
"""

from src import format_br as br
from src.letter.facts import CLASSES, LetterContext, talk_points
from src.letter.names import short_name
from src.research.macro_schema import MacroView

# Why an asset has no month return (metrics.json "reason"), in the client's words. Each asset
# carries its own: a CDB is not a fund, and the letter must not call it one.
WHY_NO_RETURN = {
    "CVM quota missing": "fundo sem cota diária pública na CVM no período",
    "no confirmed CNPJ": "fundo sem cota diária pública na CVM no período",
    "B3 close missing": "ação sem fechamento da B3 no período",
    "no public daily price for this bond": "título sem preço diário público",
    "matured before the reference date": "título que já venceu",
    "FIDC monthly report missing": "fundo que só publica o rendimento uma vez por mês, ainda sem o deste mês",
}


def scenario(candidates: dict, macro: MacroView | None, hidden: set[str], reduced: set[str]) -> list[dict]:
    """Each theme of the macro view, with what it means for this portfolio (config/research_mapping.yaml).

    The holdings the plan reduces are listed apart: a theme may favor one of them
    (Riza is CDI-linked) while the plan reduces it for another reason (the private
    credit cap), and the letter must not say the first without the second.
    """
    if macro is None:
        return []
    rules = {r["id"]: r for r in candidates["research"].get("active_rules", [])}
    affected = {}
    for h in candidates["holdings"]:
        if h["asset"] in hidden:
            continue
        for rule_id in h["lenses"]["research"].get("rules", []):
            affected.setdefault(rule_id, []).append(h["asset"])
    themes = []
    for t in macro.themes:
        effects = [
            {
                "why": r["why"],
                "effect": r["effects"],
                "holdings": [short_name(a) for a in affected.get(r["id"], []) if a not in reduced],
                "holdings_the_plan_reduces": [short_name(a) for a in affected.get(r["id"], []) if a in reduced],
            }
            for r in rules.values()
            if r["when"]["theme"] == t.theme
        ]
        themes.append(
            {
                "theme": t.theme,
                "direction": t.direction,
                "summary": t.summary,
                "quote": t.evidence,
                "for_this_portfolio": effects,
            }
        )
    return themes


def brief(
    ctx: LetterContext,
    metrics: dict,
    candidates: dict,
    plan: dict,
    macro: MacroView | None,
    profile: dict,
    advisor_note: str = "",
) -> dict:
    """What the LLM sees: the fact sheet and what each part of the letter needs.

    No client name, account or statement, and nothing about the hidden assets.
    The advisor's note (advisor.yaml) is added only when there is one, for wording.
    """
    hidden = {h["asset"] for h in ctx.hidden}
    note = {"advisor_note": advisor_note} if advisor_note else {}
    return {
        "profile": {
            "label": profile["label"],
            "goal": profile["goal"],
            "compare_with": profile["benchmarks"] + ["Ibovespa only for the stock part"],
        },
        "facts": [{"value": f.value, "means": f.label, "name_it_with": f.anchors} for f in ctx.facts],
        "month": {
            "positions": [
                {
                    "asset": short_name(p["name"]),
                    "class": CLASSES.get(p["asset_class"], ("sem classe",))[0],  # never left to the LLM to guess
                    "month_return": next((f.value for f in ctx.facts if f.key == f"return_{p['name']}"), None),
                }
                for p in metrics["positions"]
                if p["name"] not in hidden
            ],
            "without_month_return": [
                {"asset": short_name(x["name"]), "why": WHY_NO_RETURN[x["reason"]]}
                for x in metrics["month"]["all_with_data"]["without_return"]
                if x["name"] not in hidden
            ],
        },
        "scenario": scenario(
            candidates, macro, hidden, reduced={m["asset"] for m in plan["moves"] if m["action"] == "reduce"}
        ),
        "plan": {
            "summary": plan["summary"],
            "moves": [
                {
                    "action": "reduzir" if m["action"] == "reduce" else "aplicar",
                    "asset": short_name(m["asset"]),
                    "amount": br.brl(m["amount_brl"]),
                    "share_of_purchases": f"{m['share_pct']}%" if m["share_pct"] else None,
                    "why": m["rationale"],
                    "description": m["description"],
                }
                for m in plan["moves"]
            ],
        },
        "talk_points": talk_points(candidates, metrics, profile),
        **note,
    }
