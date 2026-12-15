"""Make a copy of the Rivet project that runs in the Rivet app with one client's real inputs.

In the Rivet app, Run gives each Graph Input node its Default Value. The project
in rivet/ has none, because the pipeline passes the inputs from Python, so a
graph run there would start empty. Every LLM step saves the inputs its graph
received (graph_inputs/<graph>.json); this script copies the project and puts
those inputs in as Default Values. In the copy, each of the four graphs can be
run, inspected and changed in the app with the same inputs the pipeline used.

The copy holds client data, so it stays in output/ (ignored by git).

    python run.py --client albert --date 2025-05-07          # first: saves the inputs
    python scripts/rivet_demo.py --client albert --date 2025-05-07
"""

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # run as a script from any folder

from src.llm.checked_call import GRAPH_INPUTS_DIR  # noqa: E402
from src.llm.rivet import project_with_inputs  # noqa: E402
from src.paths import ROOT, client_output_dir, monthly_output_dir  # noqa: E402

DEMO_FILE = "rivet_demo.rivet-project"


def saved_inputs(folders: list[Path]) -> dict[str, dict]:
    """The inputs each graph received in a run, by graph name."""
    return {
        file.stem: json.loads(file.read_text(encoding="utf-8"))
        for folder in folders
        for file in sorted((folder / GRAPH_INPUTS_DIR).glob("*.json"))
    }


def main() -> None:
    """Write output/<client>/<YYYY-MM>/rivet_demo.rivet-project from the run's saved inputs."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--client", required=True, help="folder name in data/clients, e.g. albert")
    parser.add_argument("--date", required=True, help="letter date, YYYY-MM-DD")
    args = parser.parse_args()

    month = datetime.strptime(args.date, "%Y-%m-%d").strftime("%Y-%m")
    out_dir = client_output_dir(args.client, month)
    inputs = saved_inputs([monthly_output_dir(month), out_dir])
    if not inputs:
        raise SystemExit(
            f"No saved inputs for {args.client} in {month}: run run.py with the same client and date first."
        )

    path = project_with_inputs(inputs, out_dir / DEMO_FILE, label=f"{args.client}, {month}")
    print(f"{path.relative_to(ROOT)}: graphs with inputs: {', '.join(sorted(inputs))}")
    print("Open it in the Rivet app (File > Open Project), pick a graph on the left and press Run.")


if __name__ == "__main__":
    main()
