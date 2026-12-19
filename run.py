"""Generate the monthly investment letter for one client on one reference date.

Usage:
    python run.py --client albert --date 2025-05-07 [--refresh [STEP ...]]

One run = one client + one reference date = one letter. Every step writes its
result to output/<client>/<YYYY-MM>/, so any number in the letter can be traced
back to the file (and the input) that produced it. The macro view is read once
per month for every client and kept in output/_monthly/<YYYY-MM>/.

The advisor reads revisao.html, writes their decisions in advisor.yaml in the
same folder (src/decisions.py) and runs the same command again: the cache
reruns only the steps those decisions change.
"""

import argparse
import sys
from datetime import date
from pathlib import Path

from src import format_br as br
from src.advisor.sheet import build_sheet
from src.decisions import FILE_NAME as DECISIONS_FILE
from src.decisions import DecisionError, Decisions, load_decisions
from src.files import read_json
from src.ingest.statement import build_portfolio
from src.judge.judge import JudgeRejected, build_judgement
from src.letter.letter import build_letter
from src.llm.checked_call import StepRejected
from src.metrics.month import build_metrics
from src.paths import CLIENTS_DIR, MARKET_DIR, ROOT, client_output_dir, monthly_output_dir
from src.qa.check import ChecksFailed
from src.recommend.plan import build_recommendations
from src.render.email_draft import build_email
from src.render.pdf import build_pdf
from src.research.macro_schema import MacroView
from src.research.macro_view import build_macro_view
from src.rules.candidates import build_candidates_file

# Who does each step: code where exactness matters, the LLM only where language matters.
STEPS = [
    ("statement", "portfolio.json", "LLM extracts the statement; code reconciles every total"),
    ("metrics", "metrics.json", "code computes month returns, allocation and data alerts"),
    ("macro_view", "macro_view.json", "LLM reads the research once per month, with evidence quotes"),
    ("candidates", "candidates.json", "code applies the risk profile rules"),
    ("recommend", "recommendations.json", "LLM picks within the candidates; code validates"),
    ("letter", "letter.json", "LLM writes the letter; code checks every number"),
    ("render", "letter.pdf", "code renders the HTML template to PDF (max 2 pages) and drafts the email"),
    ("judge", "judge.json", "a second LLM scores how the letter reads (1-5); it never changes it"),
    ("advisor", "revisao.html", "code builds the advisor sheet: what to confirm, decide and send"),
]
LLM_STEPS = ["statement", "macro_view", "recommend", "letter", "judge"]


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Read the command line. args.refresh becomes {step: True/False} for every LLM step."""
    parser = argparse.ArgumentParser(description="Generate the monthly investment letter for one client.")
    parser.add_argument("--client", required=True, help="client id: a folder under data/clients/ (e.g. albert)")
    parser.add_argument(
        "--date",
        required=True,
        type=date.fromisoformat,
        help="reference date of the letter, YYYY-MM-DD (e.g. 2025-05-07)",
    )
    parser.add_argument(
        "--refresh",
        nargs="*",
        choices=LLM_STEPS,
        metavar="STEP",
        help="call the LLM again even if a cached answer exists: every LLM step, or only the ones "
        f"named ({', '.join(LLM_STEPS)})",
    )
    args = parser.parse_args(argv)
    named = args.refresh
    args.refresh = {step: named is not None and (not named or step in named) for step in LLM_STEPS}
    return args


def input_files(client: str, reference: date) -> tuple[Path, Path | None]:
    """The client's folder (the run stops without it) and the case price file of the date, if there is one.

    The price file is only compared with the B3 closes (step 2), so a date without one still runs.
    """
    client_dir = CLIENTS_DIR / client
    if not client_dir.is_dir():
        raise SystemExit(f"Client folder not found: {client_dir} (see data/README.md)")
    price_file = MARKET_DIR / f"stock_prices_{reference}.csv"
    return client_dir, price_file if price_file.exists() else None


def run_pipeline(args: argparse.Namespace) -> None:
    """Run every step in order, printing what each one produced."""
    client_dir, price_file = input_files(args.client, args.date)
    month = args.date.strftime("%Y-%m")
    out_dir = client_output_dir(args.client, month)
    out_dir.mkdir(parents=True, exist_ok=True)
    print(f"Client: {args.client} | reference date: {args.date} | output: {out_dir.relative_to(ROOT)}")
    decisions = load_decisions(out_dir)
    report_decisions(decisions)

    portfolio_file = build_portfolio(client_dir, out_dir, refresh=args.refresh["statement"])
    print(f"  [done] statement   -> {portfolio_file.name}")

    metrics_file = build_metrics(portfolio_file, args.date, price_file, out_dir)
    report_metrics(read_json(metrics_file))

    macro_file = build_macro_view(args.date, monthly_output_dir(month), refresh=args.refresh["macro_view"])
    macro = MacroView.model_validate(read_json(macro_file))
    report_macro_view(macro, macro_file, args.date)

    candidates_file = build_candidates_file(
        metrics_file, client_dir, out_dir, args.date, macro_file, decisions.remove, decisions.keep
    )
    report_candidates(read_json(candidates_file))

    plan_file = build_recommendations(candidates_file, macro, out_dir, refresh=args.refresh["recommend"])
    report_plan(read_json(plan_file))

    letter_file = build_letter(
        out_dir, macro, refresh=args.refresh["letter"], advisor_note=decisions.note, confirmed=decisions.confirmed
    )
    report_letter(read_json(letter_file))

    render_file = build_pdf(out_dir)
    report_render(read_json(render_file))

    email_file = build_email(out_dir)
    print(f"  [done] email       -> {email_file.name} (PDF attached; the advisor adds the client's address and sends)")

    try:
        report_judge(read_json(build_judgement(out_dir, refresh=args.refresh["judge"])))
    except JudgeRejected as rejected:  # a score is a pointer, not a gate: the letter goes on without one
        print(f"  [no score] judge   -> {rejected.report.name}: the advisor sheet asks for a careful reading")

    command = f"python run.py --client {args.client} --date {args.date}"
    sheet_file = build_sheet(out_dir, monthly_output_dir(month), command)
    print(f"  [done] advisor     -> {sheet_file.name} (open it to confirm, decide and send)")


# ---------- what each step prints ----------


def report_decisions(decisions: Decisions) -> None:
    """The advisor's decisions in effect, if there is an advisor.yaml."""
    if decisions:
        shown = {k: v for k, v in decisions.as_dict().items() if v}
        print(f"  [advisor] {DECISIONS_FILE}: " + "; ".join(f"{k} {v}" for k, v in shown.items()))


def report_metrics(metrics: dict) -> None:
    """The data alerts: what the advisor must look at."""
    alerts = metrics["alerts"]
    print(f"  [done] metrics     -> metrics.json ({len(alerts)} alerts for the advisor)")
    for alert in alerts:
        print(f"    - [{alert['severity']}] {alert['message']}")


def report_macro_view(macro: MacroView, macro_file: Path, reference: date) -> None:
    """Which report was read, how old it is, and each theme's direction."""
    age = (reference - date.fromisoformat(macro.report_date)).days
    print(
        f"  [done] macro_view  -> {macro_file.relative_to(ROOT)} "
        f"(report of {macro.report_date}, {age} days before the letter)"
    )
    print("    - " + ", ".join(f"{t.theme} {t.direction}" for t in macro.themes))


def report_candidates(candidates: dict) -> None:
    """How many moves the profile allows, and how many items need a review."""
    print(
        f"  [done] candidates  -> candidates.json (profile {candidates['profile']['label']}: "
        f"{len(candidates['candidates'])} candidates, {len(candidates['reviews'])} items to review)"
    )
    if candidates["research"]["note"]:
        print(f"    - {candidates['research']['note']}")
    for removed in candidates["advisor"]["removed"]:
        print(f"    - left out by the advisor: {removed['id']} ({removed['action']} {removed['asset']})")
    for kept in candidates["advisor"]["kept"]:
        print(f"    - kept by the advisor, not reduced: {kept['asset']}")


def report_plan(plan: dict) -> None:
    """The moves of the plan, with the amounts computed by code."""
    totals = plan["totals"]
    print(
        f"  [done] recommend   -> recommendations.json ({len(plan['moves'])} moves: purchases "
        f"{br.brl(totals['purchases_brl'])}, reductions {br.brl(totals['reductions_brl'])})"
    )
    for move in plan["moves"]:
        print(f"    - {move['candidate_id']} {move['action']} {move['asset']}: {br.brl(move['amount_brl'])}")


def report_letter(letter: dict) -> None:
    """The letter's checks and length, and what the advisor must confirm before sending."""
    print(
        f"  [done] letter      -> letter.json ({letter['checks']['passed']} checks passed, "
        f"{letter['words']['whole_letter']} words; text in letter.txt)"
    )
    for alert in letter["alerts"]["to_confirm"]:
        print(f"    - confirm before sending [{alert['id']}]: {alert['message']}")
    if letter["alerts"]["confirmed"]:
        print(f"    - confirmed by the advisor: {', '.join(a['id'] for a in letter['alerts']['confirmed'])}")


def report_render(render: dict) -> None:
    """The PDF, its pages and its checks."""
    print(
        f"  [done] render      -> {render['pdf']} ({render['pages']} pages, "
        f"{render['checks']['passed']} checks passed; the page itself in letter.html)"
    )
    if render.get("left_out_to_fit"):
        print(f"    - charts left out to fit in two pages: {', '.join(render['left_out_to_fit'])}")


def report_judge(judge: dict) -> None:
    """The judge's scores, and the criteria the advisor should read first."""
    verdicts = ", ".join(f"{name} {v['verdict']}" for name, v in judge["verdicts"].items())
    passed = len(judge["verdicts"]) - len(judge["failed"])
    print(f"  [done] judge       -> judge.json (passed {passed} of {len(judge['verdicts'])}: {verdicts})")
    for name in judge["failed"]:
        print(f"    - read: {judge['verdicts'][name]['label']}: {judge['verdicts'][name]['critique']}")


def report_rejection(rejected: ChecksFailed) -> None:
    """A step's output failed its checks: show why. No letter is better than a wrong one."""
    print(f"  [stopped] {rejected.step}: {rejected}")
    for check in rejected.failures:
        print(f"    - {check.name}: {check.detail}")
    if isinstance(rejected, StepRejected):
        print("    The answer is cached: rerun with --refresh to ask the model again.")


def main(argv: list[str] | None = None) -> None:
    """Entry point: run the pipeline; exit with code 1 if a step's output was rejected."""
    sys.stdout.reconfigure(encoding="utf-8")  # alerts are in Portuguese; Windows consoles default to cp1252
    args = parse_args(argv)
    try:
        run_pipeline(args)
    except ChecksFailed as rejected:
        report_rejection(rejected)
        raise SystemExit(1) from None
    except DecisionError as error:  # the advisor's file: fix it and run again
        print(f"  [stopped] {error}")
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
