"""Measure how reliably each model writes a letter that passes every check.

Runs step 6 several times per model on each client's data (Albert, and the test
client Beatriz, whose month has losses), exactly as run.py does
(first attempt and, if a check fails, one correction attempt), and counts:
  - first try: letters that passed every check on the first attempt;
  - accepted:  letters that passed every check after at most two attempts;
  - which checks failed on the first attempt, and the length of the letter.
There is no golden letter: writing is judgment. The checks guarantee the numbers,
names and rules; reading the letters (saved in the details file) judges the rest.

    python scripts/eval_letter.py --models gpt-4.1 gpt-4.1-mini --runs 5 --scenarios albert beatriz

Needs the outputs of run.py for each client on 2025-05-07. The project file is
copied with only the model changed.
"""

import sys
from collections import Counter
from collections.abc import Callable
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # run as a script from any folder

from src.files import read_json  # noqa: E402
from src.letter.compose import plain_text  # noqa: E402
from src.letter.letter import GRAPH, prepare, write_and_check  # noqa: E402
from src.llm import evaluation  # noqa: E402
from src.paths import ROOT, client_output_dir, monthly_output_dir  # noqa: E402
from src.research.macro_schema import MacroView  # noqa: E402

MACRO = MacroView.model_validate(read_json(monthly_output_dir("2025-05") / "macro_view.json"))
CLIENTS = ["albert", "beatriz"]


def one_run_for(client: str) -> Callable[[Path, Path], dict]:
    """The function that writes one client's letter once and keeps its text and failed checks."""
    ctx, inputs, assemble, _ = prepare(client_output_dir(client, "2025-05"), MACRO)

    def one_run(project: Path, cache_file: Path) -> dict:
        """Write the letter once and keep its text and failed checks."""
        record, letter, checks = write_and_check(ctx, inputs, assemble, cache_file, refresh=True, project_file=project)
        answer = record["answer"]
        return {
            "client": client,
            "attempts": record["attempts"],
            "accepted": all(c.passed for c in checks),
            "words": len(" ".join(answer.values()).split()) if isinstance(answer, dict) else None,
            "last_failures": [c.name for c in checks if not c.passed],
            "first_failures": [
                c["name"] + ": " + c.get("detail", "")[:300] for c in record["attempts"][0]["failed_checks"]
            ],
            "text": plain_text(assemble(letter)) if letter else "",
        }

    return one_run


def main() -> None:
    """Run the evaluation and print, per client, one line per model with the checks failed on the first try."""
    args = evaluation.parse_args(
        "Measure how reliably each model writes a letter that passes every check.", scenarios=CLIENTS
    )
    details = []
    for client in args.scenarios:
        results = evaluation.run_models(GRAPH, args.models, args.runs, one_run_for(client))
        details += results
        print(f"\n== {client}")
        print(evaluation.header_line(f"{'words':>8}"))
        for model in args.models:
            runs = evaluation.finished_runs(results, model)
            words = sum(r["words"] or 0 for r in runs) / (len(runs) or 1)
            print(evaluation.summary_line(model, evaluation.model_stats(results, model), f"{words:>8.0f}"))
            first_failures = Counter(c["name"] for r in runs for c in r["attempts"][0]["failed_checks"])
            for name, count in first_failures.most_common():
                print(f"    first try failed {count}x: {name}")
            for r in runs:
                if not r["accepted"]:
                    print(f"    REJECTED after 2 attempts: {r['last_failures']}")
    print(f"details: {evaluation.save_details('letter', details).relative_to(ROOT)}")


if __name__ == "__main__":
    main()
