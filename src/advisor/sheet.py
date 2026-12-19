"""Step 9: the advisor sheet (revisao.html), next to the letter. Code only, no LLM.

The project does not send the letter: the advisor does, after this sheet. It is
a review form, read top to bottom:
  - Summary: ready to send, or how many points to confirm first; the automatic
    checks, the PDF, the judge's verdicts.
  - How to use the sheet, in four steps (confirm, decide, apply, send).
  1. Points to confirm before sending, each with a "confirmed" box.
  2. The letter's suggestions: amount, why, and the advisor's decision for
     each. By default everything stays. What the profile requires is marked
     "obrigatória" and offers no choice (src/rules/candidates.py,
     advisor_limits); the limits in effect are written under the table.
  3. Points to talk about with the client.
  4. The judge's reading: score, weakest passage, why.
  5. The decisions as advisor.yaml text. A small script in the page rewrites it
     as the advisor ticks boxes (no server, nothing sent anywhere); the advisor
     saves it next to the letter and runs the command again. Without the
     script, the text shows the decisions in effect.
  6. Traceability: checks by step, what each model received, where each number comes from.
The page only reads the steps' files: what it shows was decided and checked before.
"""

import json
import os
from datetime import date
from pathlib import Path

from jinja2 import Environment, FileSystemLoader
from markupsafe import Markup

from src import format_br as br
from src.decisions import FILE_NAME as DECISIONS_FILE
from src.files import read_json

TEMPLATES = Path(__file__).parent / "templates"
SHEET = "revisao.html"

# Why code made a candidate, as the advisor reads it (codes from step 4, src/rules/candidates.py).
REASONS = {
    "private_credit_above_limit": "crédito privado acima do teto do perfil",
    "single_position_above_limit": "um só ativo acima do limite por ativo do perfil",
    "class_band_above_limit": "classe acima da faixa do perfil",
    "unconfirmed_R2": "classificação de crédito não confirmada (regra R2)",
    "not_allowed_R2": "classificação de crédito abaixo da que o perfil pede (regra R2)",
    "unconfirmed_R1": "regra de ações do perfil não confirmada (regra R1)",
    "not_allowed_R1": "ação fora da regra do perfil (regra R1)",
    "research_unfavorable": "cenário do research da XP desfavorável",
    "class_below_band": "classe abaixo da faixa do perfil",
    "class_has_room": "classe com espaço dentro da faixa do perfil",
    "no_universe_product_for_class": "sem produto da lista para a classe: fundo que o cliente já tem",
    "large_monthly_drop": "queda grande no mês",
    "matured": "título vencido",
}
# Alert codes from step 2 (src/metrics/month.py), as short titles.
ALERTS = {
    "large_monthly_move": "Variação grande no mês",
    "fund_quota_missing": "Fundo sem cota pública no mês",
    "fund_monthly_report": "Fundo com rendimento só mensal (FIDC)",
    "fund_without_cnpj": "Fundo sem CNPJ confirmado",
    "matured_bond": "Título vencido no extrato",
    "stale_statement_quote": "Cotas do extrato desatualizadas",
    "stock_close_missing": "Ação sem fechamento da B3",
    "price_file_differs": "Arquivo de preços do case diferente da B3",
    "asset_not_in_master": "Ativo sem cadastro",
    "statement_date_differs": "Data do extrato diferente da carta",
}
CLASS_NAMES = {
    "fixed_income": "Renda fixa e crédito",
    "multimarket": "Multimercado",
    "equity": "Ações e fundos de ações",
    "cash": "Saldo em conta",
}
# The charts step 7 may leave out to fit two pages (src/render/pdf.py OPTIONAL_FIGURES).
CHARTS = {
    "contributions": "de onde veio o resultado",
    "allocation": "alocação hoje e após os ajustes",
    "month_returns": "rendimento do mês",
}
RESEARCH = {
    "favorable": "favorável",
    "neutral": "neutro",
    "unknown": "sem leitura",
    "mixed": "misto",
    "unfavorable": "desfavorável",
}
# Each LLM graph: what it does, where its inputs and its record are, and what it never saw.
GRAPHS = [
    ("extract_statement", "Leitura do extrato", "client", "portfolio.json", "o extrato inteiro (é o trabalho dele)"),
    ("read_macro_view", "Leitura do research", "monthly", "macro_view_extraction.json", "só o relatório da XP"),
    ("recommend", "Plano de sugestões", "client", "recommendations.json", "sem nome nem extrato"),
    ("write_letter", "Texto da carta", "client", "letter.json", "sem nome, conta, extrato ou o título vencido"),
    ("judge_letter", "Leitura automática", "client", "judge.json", "só os parágrafos da carta, sem a saudação"),
]
# Each step's file and its name in the summary.
CHECKED_FILES = {
    "portfolio.json": "extrato",
    "recommendations.json": "plano",
    "letter.json": "texto da carta",
    "render.json": "PDF",
    "judge.json": "leitura automática",
}


def _read(folder: Path, name: str) -> dict | None:
    """A step's file, or None if the step did not write it (a judge without a score)."""
    path = folder / name
    return read_json(path) if path.exists() else None


def _attempts(record: dict) -> list[dict]:
    """The LLM attempts in a step's file, wherever the step keeps them."""
    for key in ("llm", "extraction"):
        if isinstance(record.get(key), dict):
            return record[key]["attempts"]
    return record.get("attempts", [])


def _count(n: int, one: str, many: str) -> str:
    """'1 ponto', '4 pontos'."""
    return f"{n} {one if n == 1 else many}"


def status(letter: dict, judge: dict | None, render: dict) -> dict:
    """Can the letter be sent: the alerts left to confirm, the judge's verdicts, the PDF."""
    to_confirm = len(letter["alerts"]["to_confirm"])
    ready = to_confirm == 0
    pending = f"Pendente: confirme {_count(to_confirm, 'ponto', 'pontos')} antes do envio"
    return {
        "ready": ready,
        "label": "Pronta para envio" if ready else pending,
        "judge": None
        if judge is None
        else {"passed": len(judge["verdicts"]) - len(judge["failed"]), "total": len(judge["verdicts"])},
        "to_read": [judge["verdicts"][name]["label"] for name in judge["failed"]] if judge else [],
        "pages": render["pages"],
        "left_out": [CHARTS.get(name, name) for name in render.get("left_out_to_fit", [])],
    }


def alert_rows(letter: dict) -> list[dict]:
    """Every alert, those still to confirm first: a title, what to check, and whether it was confirmed."""
    return [
        {
            "id": a["id"],
            "title": ALERTS.get(a["id"].split(":")[0], a["id"]),
            "message": a["message"],
            "confirmed": confirmed,
        }
        for confirmed, key in ((False, "to_confirm"), (True, "confirmed"))
        for a in letter["alerts"][key]
    ]


def decision(candidate: dict, limits: dict) -> dict:
    """What the advisor may decide about one candidate: nothing when the profile requires it.

    Returns {"required": why}, {"keep": holding} for a reduction the advisor may
    drop this month, or {"remove": id} for a purchase they may take out.
    """
    if candidate["id"] in limits["required"]:
        return {"required": "corrige um limite do perfil"}
    for group in limits["keep_one_of"]:
        if group["ids"] == [candidate["id"]]:
            if group["class"] == "cash":
                return {"required": "única aplicação para o dinheiro a investir"}
            return {"required": f"única aplicação em {CLASS_NAMES[group['class']].lower()}, abaixo da faixa"}
    if candidate["action"] == "reduce":
        return {"keep": candidate["asset"]}
    return {"remove": candidate["id"]}


def suggestion_rows(plan: dict, candidates: dict, facts: list[dict]) -> list[dict]:
    """Each move of the letter: amount, why (profile rule, research) and what the advisor may decide."""
    by_id = {c["id"]: c for c in candidates["candidates"]}
    limits = candidates["advisor"]["limits"]
    rates = {f["key"].removeprefix("rate_"): f["value"] for f in facts if f["key"].startswith("rate_")}
    return [
        {
            "id": m["candidate_id"],
            "action": "Reduzir" if m["action"] == "reduce" else "Aplicar",
            "asset": m["asset"] + (f" ({rates[m['candidate_id']]})" if m["candidate_id"] in rates else ""),
            "amount": br.brl(m["amount_brl"]),
            "share": f"{m['share_pct']}% do valor a aplicar" if m["share_pct"] else "",
            "why": [REASONS.get(r, r) for r in m["reasons"]],
            "research": RESEARCH.get(m["research"], m["research"]),
            # The sentence of the XP report behind the research label, word for word.
            "quotes": [
                f"{RESEARCH.get(b['effect'], b['effect'])}: “{b['quote']}”" for b in m.get("research_behind", [])
            ],
            "decision": decision(by_id[m["candidate_id"]], limits),
        }
        for m in plan["moves"]
    ]


LIMIT_NAMES = {"private_credit": "Crédito privado", "single_position": "Um só ativo"}


def after_plan_rows(plan: dict) -> list[str]:
    """The profile limits still broken after this month's plan, and how many more letters they take."""
    rows = []
    for row in plan.get("limits_after_plan", []):
        if row["limit"] == "class_band":
            what = f"{CLASS_NAMES[row['assets'][0]]} acima da faixa"
        else:
            what = f"{LIMIT_NAMES[row['limit']]} ({', '.join(row['assets'])})"
        letters = _count(row["more_letters"], "carta", "cartas")
        rows.append(
            f"{what}: {br.pct(row['share_after_pct'])} do patrimônio depois deste plano, limite de "
            f"{br.pct(row['limit_pct'], 0)}. Faltam {br.brl(row['excess_after_brl'])}: cerca de {letters} a mais "
            "no limite mensal, se não sobrar dinheiro parado."
        )
    return rows


def other_rows(plan: dict, candidates: dict) -> list[dict]:
    """What the profile allows and the plan did not use: the plan may use it if a suggestion is taken out."""
    chosen = {m["candidate_id"] for m in plan["moves"]}
    limits = candidates["advisor"]["limits"]
    return [
        {
            "id": c["id"],
            "action": "Reduzir" if c["action"] == "reduce" else "Aplicar",
            "asset": c["asset"],
            "class": CLASS_NAMES[c["asset_class"]],
            "why": [REASONS.get(r, r) for r in c["reasons"]],
            "decision": decision(c, limits),
        }
        for c in candidates["candidates"]
        if c["id"] not in chosen
    ]


def limit_groups(candidates: dict) -> list[dict]:
    """The purchases of which at least one must stay, each with the rule in words (for the notes and the script)."""
    groups = []
    for g in candidates["advisor"]["limits"]["keep_one_of"]:
        below = f"{CLASS_NAMES[g['class']].lower()} está abaixo da faixa do perfil"
        if g["class"] == "cash":
            rule = "há dinheiro a aplicar (saldo acima da faixa do perfil e o que as reduções liberam)"
            rule += ": fica pelo menos uma aplicação"
        elif len(g["ids"]) == 1:
            rule = f"{below}: fica {g['ids'][0]}, a única aplicação da classe"
        else:
            rule = f"{below}: fica pelo menos uma de {', '.join(g['ids'])}"
        groups.append({"ids": g["ids"], "rule": rule})
    return groups


def limit_notes(candidates: dict) -> list[str]:
    """The profile's limits on the advisor's decisions, as sentences under the suggestions."""
    by_id = {c["id"]: c for c in candidates["candidates"]}
    required = [f"{i} {by_id[i]['asset']}" for i in candidates["advisor"]["limits"]["required"]]
    notes = [f"Reduções que corrigem um limite do perfil ficam na carta: {'; '.join(required)}."] if required else []
    return notes + [f"{g['rule'][0].upper()}{g['rule'][1:]}." for g in limit_groups(candidates)]


def checks_summary(files: dict[str, dict | None]) -> list[dict]:
    """How many checks each step's output passed, with the file to open."""
    return [
        {"step": label, "file": name, "passed": files[name]["checks"]["passed"]}
        for name, label in CHECKED_FILES.items()
        if files.get(name)
    ]


def llm_inputs(out_dir: Path, monthly_dir: Path) -> list[dict]:
    """Each LLM graph: its inputs file (relative link), tokens used, and what it never saw."""
    rows = []
    for graph, label, where, record_file, saw in GRAPHS:
        folder = out_dir if where == "client" else monthly_dir
        record = _read(folder, record_file)
        if record is None:
            continue
        inputs = folder / "graph_inputs" / f"{graph}.json"
        rows.append(
            {
                "label": label,
                "graph": graph,
                "inputs": Path(os.path.relpath(inputs, out_dir)).as_posix(),  # a link from the sheet
                "tokens": br.number(sum(a["tokens"]["total_tokens"] or 0 for a in _attempts(record)), 0),
                "attempts": len(_attempts(record)),
                "saw": saw,
            }
        )
    return rows


def _listed(values: list[str]) -> str:
    """A YAML flow list written as the page's script writes it (JSON is valid YAML)."""
    return json.dumps(values, ensure_ascii=False, separators=(",", ":"))


def decisions_template(letter: dict, command: str) -> str:
    """The decisions in effect as advisor.yaml text, the same lines the page's script writes."""
    decided = letter["advisor"]
    return "\n".join(
        [
            f"# {DECISIONS_FILE}: suas decisões para esta carta.",
            f"# Salve este texto como {DECISIONS_FILE} na pasta desta folha e rode:",
            f"#   {command}",
            f"remove: {_listed([r['id'] for r in decided['removed']])}",
            f"keep: {_listed([k['asset'] for k in decided['kept']])}",
            f"confirmed: {_listed([a['id'] for a in letter['alerts']['confirmed']])}",
            f"note: {json.dumps(decided['note'], ensure_ascii=False)}",
        ]
    )


def sheet_html(out_dir: Path, monthly_dir: Path, command: str) -> str:
    """The whole sheet, from the files in out_dir (client) and monthly_dir (research)."""
    names = ["portfolio.json", "candidates.json", "recommendations.json", "letter.json", "render.json", "judge.json"]
    files = {name: _read(out_dir, name) for name in names}
    letter, plan, candidates = files["letter.json"], files["recommendations.json"], files["candidates.json"]
    statement = files["portfolio.json"]["statement"]
    env = Environment(loader=FileSystemLoader(TEMPLATES), autoescape=True)
    return env.get_template("revisao.html.j2").render(
        client=statement["client_name"],
        account=statement["account"],
        profile=candidates["profile"]["label"],
        reference_date=br.day(date.fromisoformat(letter["reference_date"])),
        folder=str(out_dir.resolve()),
        command=command,
        status=status(letter, files["judge.json"], files["render.json"]),
        checks=checks_summary(files),
        alerts=alert_rows(letter),
        suggestions=suggestion_rows(plan, candidates, letter["facts"]),
        others=other_rows(plan, candidates),
        after_plan=after_plan_rows(plan),
        limit_notes=limit_notes(candidates),
        limit_groups=limit_groups(candidates),
        advisor=letter["advisor"],
        talk_points=letter["talk_points"],
        judge=files["judge.json"],
        judge_rejected=(out_dir / "judge_rejected.json").exists(),
        facts=letter["facts"],
        llm=llm_inputs(out_dir, monthly_dir),
        decisions=decisions_template(letter, command),
        css=Markup((TEMPLATES / "revisao.css").read_text(encoding="utf-8")),  # our own files, not data
        script=Markup((TEMPLATES / "revisao.js").read_text(encoding="utf-8")),
    )


def build_sheet(out_dir: Path, monthly_dir: Path, command: str) -> Path:
    """Write out_dir/revisao.html for the advisor.

    Args:
        out_dir: the client's output folder for the month, with every step's file.
        monthly_dir: the month's shared folder (the research reading).
        command: the command that made this letter, to run again after saving advisor.yaml.
    """
    out = out_dir / SHEET
    out.write_text(sheet_html(out_dir, monthly_dir, command), encoding="utf-8")
    return out
