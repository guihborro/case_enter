"""Step 6: everything computed so far -> letter.json (the client letter, checked).

Code prepares the fact sheet (facts.py): every number the letter may use,
already written the Brazilian way, with the words that name it. The LLM (Rivet
graph 'write_letter') writes five short paragraphs in Portuguese from it. Code
puts the letter together (compose.py) and checks every word the client will
read (letter_checks.py), with the pattern every LLM step follows
(src/llm/checked_call.py). The answer is cached in letter_llm.json.

The LLM never sees the client's name, account or statement: code adds the
greeting and the signature. It does not see the matured bond either, which the
advisor must confirm first. What the advisor must check before sending (the
alerts) goes to letter.json, not to the letter.
"""

import csv
import json
from datetime import date
from pathlib import Path
from typing import Callable

import yaml
from pydantic import ValidationError

from src import format_br as br
from src.letter.compose import compose, load_config, plain_text
from src.letter.facts import LetterContext, build_context, short_name, talk_points
from src.letter.letter_checks import check_text
from src.letter.letter_schema import SECTIONS, Letter
from src.llm import rivet
from src.llm.checked_call import call_with_checks, write_json
from src.qa.check import Check, failed

GRAPH = "write_letter"
ROOT = Path(__file__).resolve().parents[2]
ASSET_MASTER = ROOT / "config/asset_master.csv"
UNIVERSE = ROOT / "config/universe.csv"


class LetterRejected(Exception):
    def __init__(self, failures: list[Check], report: Path):
        self.failures = failures
        self.report = report
        super().__init__(f"{len(failures)} letter check(s) failed; see {report}")


def response_schema() -> dict:
    return Letter.model_json_schema()


def _read_csv(path: Path) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def scenario(candidates: dict, macro, hidden: set[str]) -> list[dict]:
    """Each theme of the macro view, with what it means for this portfolio (config/research_mapping.yaml)."""
    if macro is None:
        return []
    rules = {r["id"]: r for r in candidates["research"].get("active_rules", [])}
    affected = {}
    for h in candidates["holdings"]:
        if h["asset"] in hidden:
            continue
        for rule_id in h["lenses"]["research"].get("rules", []):
            affected.setdefault(rule_id, []).append(short_name(h["asset"]))
    themes = []
    for t in macro.themes:
        effects = [{"why": r["why"], "effect": r["effects"], "holdings": affected.get(r["id"], [])}
                   for r in rules.values() if r["when"]["theme"] == t.theme]
        themes.append({"theme": t.theme, "direction": t.direction, "summary": t.summary, "quote": t.evidence,
                       "for_this_portfolio": effects})
    return themes


def brief(ctx: LetterContext, metrics: dict, candidates: dict, plan: dict, macro, profile: dict) -> dict:
    """What the LLM sees: the fact sheet and what each part of the letter needs. No name, no statement."""
    hidden = {h["asset"] for h in ctx.hidden}
    return {
        "profile": {"label": profile["label"], "goal": profile["goal"],
                    "compare_with": profile["benchmarks"] + ["Ibovespa only for the stock part"]},
        "facts": [{"value": f.value, "means": f.label, "name_it_with": f.anchors} for f in ctx.facts],
        "month": {
            "positions": [{"asset": short_name(p["name"]), "month_return": next(
                (f.value for f in ctx.facts if f.key == f"return_{p['name']}"), None)}
                for p in metrics["positions"] if p["name"] not in hidden],
            "without_month_return": {
                "funds": [short_name(x["name"]) for x in metrics["month"]["all_with_data"]["without_return"]
                          if x["name"] not in hidden],
                "why": "não encontramos a cota diária pública destes fundos"},
        },
        "scenario": scenario(candidates, macro, hidden),
        "plan": {"summary": plan["summary"],
                 "moves": [{"action": "reduzir" if m["action"] == "reduce" else "aplicar",
                            "asset": short_name(m["asset"]), "amount": br.brl(m["amount_brl"]),
                            "share_of_purchases": f"{m['share_pct']}%" if m["share_pct"] else None,
                            "why": m["rationale"], "description": m["description"]} for m in plan["moves"]]},
        "talk_points": talk_points(candidates, metrics, profile),
    }


def feedback(previous: dict | None, failures: list[Check]) -> str:
    if not failures:
        return ""
    lines = "\n".join(f"- {c.name}: {c.detail}" for c in failures)
    return (
        "\nYour previous letter failed the checks below. Rewrite only the sentences needed to pass them, "
        "and keep the rest. Return the full letter.\n"
        f"Failed checks:\n{lines}\n"
        f"<previous_letter>\n{json.dumps(previous, ensure_ascii=False)}\n</previous_letter>\n"
    )


def run_all_checks(answer: dict, ctx: LetterContext, assemble) -> tuple[Letter | None, list[Check]]:
    """Schema first; then every check on the letter exactly as the client will read it."""
    try:
        letter = Letter.model_validate(answer)
    except ValidationError as error:
        return None, [Check("answer fits the schema", False, str(error)[:500])]
    written = {s: getattr(letter, s) for s in SECTIONS}
    return letter, [Check("answer fits the schema", True, "ok")] + check_text(plain_text(assemble(letter)), written, ctx)


def prepare(out_dir: Path, macro) -> tuple[LetterContext, dict, Callable[[Letter], list[dict]], dict]:
    """Read the earlier steps' files; return the context for the checks, the graph's
    inputs, the function that puts a letter together, and the metrics."""
    load = lambda name: json.loads((out_dir / name).read_text(encoding="utf-8"))  # noqa: E731
    portfolio, metrics, candidates, plan = (load(n) for n in ("portfolio.json", "metrics.json", "candidates.json",
                                                              "recommendations.json"))
    config = load_config()
    profile = yaml.safe_load((ROOT / candidates["profile"]["rules_file"]).read_text(encoding="utf-8"))
    master = {row["statement_name"]: row for row in _read_csv(ASSET_MASTER)}
    ctx = build_context(portfolio, metrics, candidates, plan, macro, master, _read_csv(UNIVERSE),
                        legal_notice=config["legal_notice"])
    hidden = {h["asset"] for h in ctx.hidden}
    reference_day = br.day(date.fromisoformat(metrics["reference_date"]))

    def assemble(letter: Letter) -> list[dict]:
        return compose(letter, config, ctx.client_first_name, ctx.advisor_name, reference_day,
                       plan, metrics, macro, hidden)

    inputs = {"brief": json.dumps(brief(ctx, metrics, candidates, plan, macro, profile), ensure_ascii=False, indent=1),
              "response_schema": response_schema()}
    return ctx, inputs, assemble, metrics


def write_and_check(ctx: LetterContext, inputs: dict, assemble, cache_file: Path, refresh: bool = False,
                    project_file: Path = rivet.PROJECT_FILE) -> tuple[dict, Letter | None, list[Check]]:
    return call_with_checks(GRAPH, inputs, "letter", lambda answer: run_all_checks(answer, ctx, assemble),
                            feedback, cache_file, refresh, project_file)


def build_letter(out_dir: Path, macro, refresh: bool = False, project_file: Path = rivet.PROJECT_FILE) -> Path:
    """Write out_dir/letter.json (and letter.txt), or raise LetterRejected with the failed checks."""
    ctx, inputs, assemble, metrics = prepare(out_dir, macro)
    record, letter, checks = write_and_check(ctx, inputs, assemble, out_dir / "letter_llm.json", refresh, project_file)
    out, rejected = out_dir / "letter.json", out_dir / "letter_rejected.json"
    failures = failed(checks)
    if failures:
        out.unlink(missing_ok=True)  # never leave an older letter that looks current
        write_json(rejected, {"failed_checks": [c.as_dict() for c in failures], "answer": record["answer"]})
        raise LetterRejected(failures, rejected)

    blocks = assemble(letter)
    text = plain_text(blocks)
    write_json(out, {
        "reference_date": metrics["reference_date"],
        "llm": {"graph": GRAPH, "created_at": record["created_at"], "attempts": record["attempts"]},
        "checks": {"passed": len(checks), "failed": 0, "details": [c.as_dict() for c in checks]},
        "words": {"written_by_llm": len("\n".join(getattr(letter, s) for s in SECTIONS).split()),
                  "whole_letter": len(text.split())},
        "blocks": blocks,
        "text": text,
        # For the advisor, not the client: what to check before sending.
        "advisor_notes": [a["message"] for a in metrics["alerts"] if a["severity"] == "review"],
        "facts": [f.__dict__ for f in ctx.facts],
    })
    rejected.unlink(missing_ok=True)
    (out_dir / "letter.txt").write_text(text, encoding="utf-8")
    return out
