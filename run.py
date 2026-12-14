"""Generate the monthly investment letter for one client on one reference date.

Usage:
    python run.py --client albert --date 2025-05-07

One run = one client + one reference date = one letter. Every step writes its
result to output/<client>/<YYYY-MM>/, so any number in the letter can be traced
back to the file (and the input) that produced it.
"""

import argparse
from datetime import date
from pathlib import Path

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
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)

    client_dir = ROOT / "data" / "clients" / args.client
    if not client_dir.is_dir():
        raise SystemExit(f"Client folder not found: {client_dir} (see data/README.md)")

    out_dir = ROOT / "output" / args.client / args.date.strftime("%Y-%m")
    out_dir.mkdir(parents=True, exist_ok=True)

    print(f"Client: {args.client} | reference date: {args.date} | output: {out_dir}")
    for name, output_file, description in STEPS:
        print(f"  [not implemented] {name:<11} -> {output_file:<21} {description}")


if __name__ == "__main__":
    main()
