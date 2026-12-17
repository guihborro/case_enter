"""Step 9: the advisor sheet (revisao.html), next to the letter. Code only, no LLM.

The project does not send the letter: the advisor does, after reading this
sheet. It answers, from the files the steps wrote, the advisor's questions in
order:
  1. Can I send it? Ready, or which alerts to confirm first; the judge's
     lowest score and what to read; the PDF's pages.
  2. What do I confirm? Each alert in plain Portuguese, with its id.
  3. What does the letter suggest, and why? Each move with its amount, the
     profile rule or research theme behind it, and the other allowed choices.
  4. What should I bring up? The holdings to talk about, and why.
  5. Can I trust it? The checks each step passed, the judge's scores with
     the passages they point to, where each number comes from, and what each
     LLM received (and what it never saw).
  6. How do I change it? advisor.yaml, filled with this letter's ids.
"""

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
    ("judge_letter", "Revisor automático", "client", "judge.json", "só os parágrafos da carta, sem a saudação"),
]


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


def status(letter: dict, judge: dict | None, render: dict) -> dict:
    """Can the letter be sent: the alerts left to confirm, the judge's lowest score, the PDF."""
    to_confirm = len(letter["alerts"]["to_confirm"])
    ready = to_confirm == 0
    return {
        "ready": ready,
        "label": "Pronta para enviar" if ready else f"Confirme {to_confirm} ponto(s) antes de enviar",
        "judge": None if judge is None else {"lowest": judge["lowest"], "average": br.number(judge["average"], 1)},
        "to_read": [judge["scores"][name]["label"] for name in judge["to_read"]] if judge else [],
        "pages": render["pages"],
        "left_out": [CHARTS.get(name, name) for name in render.get("left_out_to_fit", [])],
    }


def suggestion_rows(plan: dict, candidates: dict, facts: list[dict]) -> list[dict]:
    """Each move: amount, why (profile rule, research), and the other choices allowed in its class."""
    chosen = {m["candidate_id"] for m in plan["moves"]}
    rates = {f["key"].removeprefix("rate_"): f["value"] for f in facts if f["key"].startswith("rate_")}
    rows = []
    for m in plan["moves"]:
        others = [
            f"{c['id']} {c['asset']}"
            for c in candidates["candidates"]
            if c["id"] not in chosen and c["action"] == m["action"] and c["asset_class"] == m["asset_class"]
        ]
        reduce = m["action"] == "reduce"
        none = "nenhuma: o perfil pede esta redução" if reduce else "nenhuma na classe"
        rows.append(
            {
                "id": m["candidate_id"],
                "action": "Reduzir" if reduce else "Aplicar",
                "asset": m["asset"] + (f" ({rates[m['candidate_id']]})" if m["candidate_id"] in rates else ""),
                "amount": br.brl(m["amount_brl"]),
                "share": f"{m['share_pct']}% das aplicações" if m["share_pct"] else "",
                "why": [REASONS.get(r, r) for r in m["reasons"]],
                "research": RESEARCH.get(m["research"], m["research"]),
                "alternatives": others or [none],
            }
        )
    return rows


def not_chosen(plan: dict, candidates: dict) -> list[str]:
    """Candidates the profile allows that the plan did not use: what the advisor could ask for instead."""
    chosen = {m["candidate_id"] for m in plan["moves"]}
    return [f"{c['id']} {c['asset']}" for c in candidates["candidates"] if c["id"] not in chosen]


def checks_passed(files: dict[str, dict | None]) -> list[dict]:
    """How many checks each step's output passed, with the file to open."""
    labels = {
        "portfolio.json": "Extrato em tabela",
        "recommendations.json": "Plano de sugestões",
        "letter.json": "Texto da carta",
        "render.json": "PDF",
        "judge.json": "Revisor automático",
    }
    return [
        {"step": label, "file": name, "passed": files[name]["checks"]["passed"]}
        for name, label in labels.items()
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


def decisions_template(letter: dict, candidates: dict, plan: dict, command: str) -> str:
    """advisor.yaml with this letter's ids in the comments and the decisions in effect filled in."""
    decided = letter["advisor"]
    reductions = [m["asset"] for m in plan["moves"] if m["action"] == "reduce"]
    alerts = [a["id"] for a in letter["alerts"]["to_confirm"] + letter["alerts"]["confirmed"]]
    ids = [f"{c['id']} ({c['asset']})" for c in candidates["candidates"]]

    def quoted(values: list[str]) -> str:
        return "[" + ", ".join(f'"{v}"' for v in values) + "]"

    return "\n".join(
        [
            f"# {DECISIONS_FILE}: o que você decidiu para esta carta. Salve-o nesta pasta e rode de novo:",
            f"#   {command}",
            "# remove: candidatos a tirar do plano. Nesta carta: " + ", ".join(ids),
            "# keep: ativos que não devem ser reduzidos neste mês. Nesta carta: " + (", ".join(reductions) or "nenhum"),
            "# confirmed: alertas já conferidos. Nesta carta: " + (", ".join(alerts) or "nenhum"),
            "# note: como escrever para este cliente (só a redação: números, plano e regras não mudam).",
            f"remove: {quoted([r['id'] for r in decided['removed']])}",
            f"keep: {quoted([k['asset'] for k in decided['kept']])}",
            f"confirmed: {quoted(decided['confirmed'])}",
            f'note: "{decided["note"]}"',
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
        reference_date=br.day(date.fromisoformat(letter["reference_date"])),
        status=status(letter, files["judge.json"], files["render.json"]),
        alerts=letter["alerts"],
        suggestions=suggestion_rows(plan, candidates, letter["facts"]),
        not_chosen=not_chosen(plan, candidates),
        advisor=letter["advisor"],
        talk_points=letter["talk_points"],
        judge=files["judge.json"],
        judge_rejected=(out_dir / "judge_rejected.json").exists(),
        facts=letter["facts"],
        checks=checks_passed(files),
        llm=llm_inputs(out_dir, monthly_dir),
        decisions=decisions_template(letter, candidates, plan, command),
        has_decisions=(out_dir / DECISIONS_FILE).exists(),
        css=Markup((TEMPLATES / "revisao.css").read_text(encoding="utf-8")),  # our own file, not data
    )


def build_sheet(out_dir: Path, monthly_dir: Path, command: str) -> Path:
    """Write out_dir/revisao.html for the advisor.

    Args:
        out_dir: the client's output folder for the month, with every step's file.
        monthly_dir: the month's shared folder (the research reading).
        command: the command that made this letter, to run again after editing advisor.yaml.
    """
    out = out_dir / SHEET
    out.write_text(sheet_html(out_dir, monthly_dir, command), encoding="utf-8")
    return out
