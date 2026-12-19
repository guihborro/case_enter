"""The configuration in config/: facts and rules written once and reviewed by a person.

The LLM never edits these files. See config/README.md for what each one holds and why.
"""

import re

from src.files import read_csv, read_yaml
from src.paths import CONFIG_DIR

ASSET_MASTER_FILE = CONFIG_DIR / "asset_master.csv"
UNIVERSE_FILE = CONFIG_DIR / "universe.csv"
PROFILES_DIR = CONFIG_DIR / "profiles"
RESEARCH_MAPPING_FILE = CONFIG_DIR / "research_mapping.yaml"
LETTER_FILE = CONFIG_DIR / "letter.yaml"


def load_asset_master() -> dict[str, dict]:
    """Every asset that appears in a statement, by its name in the statement.

    Holds what the statement does not say: asset class, segments, private credit,
    credit grade, CNPJ (for the CVM quotas) and the current ticker.
    """
    return {row["statement_name"]: row for row in read_csv(ASSET_MASTER_FILE)}


def load_universe() -> list[dict]:
    """What may be suggested as a new purchase (government bonds, a bank CDB, stocks)."""
    return read_csv(UNIVERSE_FILE)


def client_profile_name(risk_profile_text: str) -> str:
    """The profile written in the client's risk profile text.

    'Classificação do Perfil de Investimento: Moderado' -> 'moderado'.
    """
    match = re.search(r"Classifica\w+ do Perfil de Investimento:\s*(\w+)", risk_profile_text)
    if not match:
        raise ValueError("Risk profile classification not found in the profile text")
    return match.group(1).lower()


def profile_file(name: str) -> str:
    """Path of a profile's rules, relative to the repository (as recorded in candidates.json)."""
    return f"config/profiles/{name}.yaml"


def load_profile(name: str) -> dict:
    """Rules of one risk profile (bands, caps, R1 and R2, limits), e.g. 'moderado'."""
    path = PROFILES_DIR / f"{name}.yaml"
    if not path.exists():
        raise FileNotFoundError(f"No rules written for profile '{name}': expected {path}")
    return read_yaml(path)


def load_research_mapping() -> dict:
    """How each macro theme and direction turns into favorable or unfavorable segments."""
    return read_yaml(RESEARCH_MAPPING_FILE)


def load_letter_config() -> dict:
    """The letter's fixed texts: title, greeting, headings, signature, legal notice, glossary and the email."""
    return read_yaml(LETTER_FILE)
