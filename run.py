"""Generate the monthly investment letter for one client on one reference date.

Usage:
    python run.py --client albert --date 2025-05-07 [--refresh]

One run = one client + one reference date = one letter. Every step writes its
result to output/<client>/<YYYY-MM>/, so any number in the letter can be traced
back to the file (and the input) that produced it. The macro view is read once
per month for every client and kept in output/_monthly/<YYYY-MM>/.
"""

import argparse
import json
import sys
from datetime import date
from pathlib import Path

from src import format_br as br
from src.ingest.statement import StatementRejected, build_portfolio
from src.metrics.month import build_metrics
from src.recommend.plan import PlanRejected, build_recommendations
from src.research.macro_schema import MacroView
from src.research.macro_view import MacroViewRejected, build_macro_view
from src.rules.candidates import build_candidates_file

ROOT = Path(__file__).resolve().parent

# Who does each step: code where exactness matters, the LLM only where language matters.
STEPS = [
    ("statement", "portfolio.json", "LLM extracts the statement; code reconciles every total"),
    ("metrics", "metrics.json", "code computes month returns, allocation and data alerts"),
    ("macro_view", "macro_view.json", "LLM reads the research once per month, with evidence quotes"),
    ("candidates", "candidates.json", "code applies the risk profile rules"),
    ("recommend", "recommendations.json", "LLM picks within the candidates; code validates"),
    ("letter", "letter.json", "LLM writes the letter; code checks every number"),
    ("render", "letter.pdf", "code renders the HTML template to PDF (max 2 pages)"),
]


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="Generate the monthly investment letter for one client."
    )
    parser.add_argument(
        "--client",
        required=True,
        help="client id: a folder under data/clients/ (e.g. albert)",
    )
    parser.add_argument(
        "--date",
        required=True,
        type=date.fromisoformat,
        help="reference date of the letter, YYYY-MM-DD (e.g. 2025-05-07)",
    )
    parser.add_argument(
        "--refresh",
        action="store_true",
        help="call the LLM again (every LLM step) even if a cached answer exists",
    )
    return parser.parse_args(argv)


def main(argv=None):
    sys.stdout.reconfigure(encoding="utf-8")  # alerts are in Portuguese; Windows consoles default to cp1252
    args = parse_args(argv)

    client_dir = ROOT / "data" / "clients" / args.client
    if not client_dir.is_dir():
        raise SystemExit(f"Client folder not found: {client_dir} (see data/README.md)")
    price_file = ROOT / "data" / "market" / f"stock_prices_{args.date}.csv"
    if not price_file.exists():
        raise SystemExit(f"Price file not found for {args.date}: {price_file}")

    out_dir = ROOT / "output" / args.client / args.date.strftime("%Y-%m")
    out_dir.mkdir(parents=True, exist_ok=True)
    print(f"Client: {args.client} | reference date: {args.date} | output: {out_dir}")

    try:
        portfolio = build_portfolio(client_dir, out_dir, refresh=args.refresh)
    except StatementRejected as rejected:
        print(f"  [stopped] statement: {rejected}")
        for check in rejected.failures:
            print(f"    - {check.name}: {check.detail}")
        print("    The answer is cached: rerun with --refresh to ask the model again.")
        raise SystemExit(1)
    print(f"  [done] statement   -> {portfolio.name}")

    metrics_file = build_metrics(portfolio, args.date, price_file, out_dir)
    alerts = json.loads(metrics_file.read_text(encoding="utf-8"))["alerts"]
    print(f"  [done] metrics     -> {metrics_file.name} ({len(alerts)} alerts for the advisor)")
    for alert in alerts:
        print(f"    - [{alert['severity']}] {alert['message']}")

    monthly_dir = ROOT / "output" / "_monthly" / args.date.strftime("%Y-%m")
    try:
        macro_file = build_macro_view(args.date, monthly_dir, refresh=args.refresh)
    except MacroViewRejected as rejected:
        print(f"  [stopped] macro_view: {rejected}")
        for check in rejected.failures:
            print(f"    - {check.name}: {check.detail}")
        print("    The answer is cached: rerun with --refresh to ask the model again.")
        raise SystemExit(1)
    view = json.loads(macro_file.read_text(encoding="utf-8"))
    age = (args.date - date.fromisoformat(view["report_date"])).days
    print(f"  [done] macro_view  -> {macro_file.relative_to(ROOT)} "
          f"(report of {view['report_date']}, {age} days before the letter)")
    print("    - " + ", ".join(f"{t['theme']} {t['direction']}" for t in view["themes"]))

    candidates_file = build_candidates_file(metrics_file, client_dir, out_dir, args.date, macro_file)
    candidates = json.loads(candidates_file.read_text(encoding="utf-8"))
    print(f"  [done] candidates  -> {candidates_file.name} (profile {candidates['profile']['label']}: "
          f"{len(candidates['candidates'])} candidates, {len(candidates['reviews'])} items to review)")
    if candidates["research"]["note"]:
        print(f"    - {candidates['research']['note']}")

    try:
        plan_file = build_recommendations(candidates_file, MacroView.model_validate(view), out_dir,
                                          refresh=args.refresh)
    except PlanRejected as rejected:
        print(f"  [stopped] recommend: {rejected}")
        for check in rejected.failures:
            print(f"    - {check.name}: {check.detail}")
        print("    The answer is cached: rerun with --refresh to ask the model again.")
        raise SystemExit(1)
    plan = json.loads(plan_file.read_text(encoding="utf-8"))
    totals = plan["totals"]
    print(f"  [done] recommend   -> {plan_file.name} ({len(plan['moves'])} moves: purchases "
          f"{br.brl(totals['purchases_brl'])}, reductions {br.brl(totals['reductions_brl'])})")
    for move in plan["moves"]:
        print(f"    - {move['candidate_id']} {move['action']} {move['asset']}: {br.brl(move['amount_brl'])}")

    for name, output_file, description in STEPS[5:]:
        print(f"  [not implemented] {name:<11} -> {output_file:<21} {description}")


if __name__ == "__main__":
    main()
