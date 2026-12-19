"""Step 6, the LLM's input: what the model needs to write each part of the letter, and nothing more.

The brief holds the fact sheet (facts.py), the month per asset, the macro view
with what each theme means for this portfolio (config/research_mapping.yaml),
the plan, and the holdings to talk about. Least data: no client name, account
or statement, and no asset the advisor must confirm first.
"""

from src import format_br as br
from src.letter.facts import CLASSES, LetterContext, talk_points
from src.letter.letter_checks import first_uses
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


# Why code suggests a move (candidates.json reason codes), in the client's words; {cls} is the
# asset class. The LLM writes the "why" from these, not from its own idea of the move.
WHY_MOVE = {
    "private_credit_above_limit": "a parte em crédito privado (dívida de empresas) passa do limite do perfil",
    "single_position_above_limit": "este investimento sozinho passa do limite que o perfil aceita para um só ativo",
    "class_band_above_limit": "a parte em {cls} passa da faixa do perfil",
    "unconfirmed_R2": "não há confirmação da nota de crédito que o perfil exige para este fundo",
    "research_unfavorable": "o cenário do relatório da XP é desfavorável para este tipo de investimento",
    "class_below_band": "a parte em {cls} está abaixo da faixa do perfil",
    "class_has_room": "a parte em {cls} tem espaço dentro da faixa do perfil",
    "no_universe_product_for_class": (
        "a lista de compra não tem outro produto de {cls}, então a sugestão é um que você já tem"
    ),
}


def move_reasons(move: dict) -> list[str]:
    """A move's reasons in the client's words (WHY_MOVE), with its asset class named."""
    cls = CLASSES.get(move["asset_class"], ("outra classe",))[0]
    return [WHY_MOVE[r].format(cls=cls) for r in move["reasons"] if r in WHY_MOVE]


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


def written_with_explanation(name: str, glossary_terms: list[dict]) -> dict:
    """{"write_it_as": "CDB BANCO BTG PACTUAL S.A. (título emitido por um banco, que paga juros)"}
    when the name holds a glossary term, else {}.

    The month paragraph names the assets left out of the month, and it comes first, so
    their names are where a term most often appears for the first time. With only the
    glossary's in_asset_names, gpt-4.1 still left the CDB unexplained in 5 of 5 first
    attempts (test client beatriz); code writes the text to copy.
    """
    explanations = [g["explain"] for g in glossary_terms if g["term"] in first_uses(name, [g])]
    return {"write_it_as": f"{name} ({'; '.join(explanations)})"} if explanations else {}


def left_out_of_month(ctx: LetterContext, metrics: dict, hidden: set[str]) -> dict:
    """{"without_month_return": [...]} with each asset left out of the month and its why, or {}.

    With nothing the letter may name (Albert: only the matured CDB, hidden until the
    advisor confirms it), the key is left out instead of sent empty: with an empty
    list and a rule saying "say nothing", gpt-4.1 still wrote "Nenhum investimento
    ficou de fora do cálculo" in 3 of 5 first attempts, which is false.
    """
    items = [
        {
            "asset": short_name(x["name"]),
            "why": WHY_NO_RETURN[x["reason"]],
            **written_with_explanation(short_name(x["name"]), ctx.glossary),
        }
        for x in metrics["month"]["all_with_data"]["without_return"]
        if x["name"] not in hidden
    ]
    return {"without_month_return": items} if items else {}


def glossary(ctx: LetterContext, metrics: dict, plan: dict) -> list[dict]:
    """The glossary for the LLM, with the asset names of this letter that contain each term.

    An asset's name is text the reader sees: "CDB BANCO BTG PACTUAL S.A." uses CDB.
    gpt-4.1 explained the term in the prose and missed it in the name in 5 of 5
    first attempts (test client beatriz), so code names those assets.
    """
    hidden = {h["asset"] for h in ctx.hidden}
    names = {short_name(p["name"]) for p in metrics["positions"] if p["name"] not in hidden}
    names |= {short_name(m["asset"]) for m in plan["moves"]} | {p["asset"] for p in ctx.talk_points}
    return [
        {
            "term": g["term"],
            "also_written": [form for form in g["forms"] if form != g["term"]],
            "explain_with": g["explain"],
            **(
                {"in_asset_names": found}
                if (found := sorted(n for n in names if g["term"] in first_uses(n, [g])))
                else {}
            ),
        }
        for g in ctx.glossary
    ]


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
    continues = set(ctx.continues)
    note = {"advisor_note": advisor_note} if advisor_note else {}
    return {
        "profile": {
            "label": profile["label"],
            "goal": profile["goal"],
            "compare_with": profile["benchmarks"] + ["Ibovespa only for the stock part"],
        },
        "facts": [{"value": f.value, "means": f.label, "name_it_with": f.anchors} for f in ctx.facts],
        "glossary": glossary(ctx, metrics, plan),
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
            **left_out_of_month(ctx, metrics, hidden),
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
                    "because": move_reasons(m),
                    "research_behind": [
                        f"{b['theme']} {b['direction']}: {b['effect']} ({b['why']})"
                        for b in m.get("research_behind", [])
                    ],
                    "continues_in_next_letters": short_name(m["asset"]) in continues,
                    "description": m["description"],
                }
                for m in plan["moves"]
            ],
        },
        "talk_points": talk_points(candidates, metrics, profile),
        **note,
    }
