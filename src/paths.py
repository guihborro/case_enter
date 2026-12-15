"""Where everything lives in the repository: the only module that knows the folder layout.

Every other module imports its paths from here, so moving a folder is a
one-line change and tests can see at a glance which files a step reads.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

CONFIG_DIR = ROOT / "config"
DATA_DIR = ROOT / "data"
CLIENTS_DIR = DATA_DIR / "clients"
MARKET_DIR = DATA_DIR / "market"
RESEARCH_DIR = DATA_DIR / "research"
EXTERNAL_CACHE_DIR = DATA_DIR / "external"  # public data downloaded by the pipeline (BCB, CVM, Yahoo)
OUTPUT_DIR = ROOT / "output"

RIVET_PROJECT = ROOT / "rivet" / "monthly_letter.rivet-project"
RIVET_RUNNER = ROOT / "rivet" / "run_graph.mjs"
ENV_FILE = ROOT / ".env"


def client_output_dir(client: str, month: str) -> Path:
    """Folder of one client's run for one month (YYYY-MM): every step writes its file there."""
    return OUTPUT_DIR / client / month


def monthly_output_dir(month: str) -> Path:
    """Folder of what is shared by every client in a month (YYYY-MM): the macro view."""
    return OUTPUT_DIR / "_monthly" / month
