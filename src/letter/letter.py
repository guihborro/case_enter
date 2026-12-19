"""Step 6: everything computed so far -> letter.json (the client letter, checked).

Code prepares the fact sheet (facts.py): every number the letter may use,
already written the Brazilian way, with the words that name it. The LLM (Rivet
graph 'write_letter') writes five short paragraphs in Portuguese from the brief
(brief.py). Code puts the letter together (compose.py) and checks every word the
client will read (letter_checks.py), with the pattern every LLM step follows
(src/llm/checked_call.py). The answer is cached in letter_llm.json.

The LLM never sees the client's name, account or statement: code adds the
greeting and the signature. It does not see the matured bond either, which the
advisor must confirm first. What the advisor must check before sending (the
alerts) goes to letter.json, not to the letter.

The advisor's decisions (advisor.yaml, src/decisions.py) reach this step in two
ways: the note goes to the LLM, for wording only, and every check still runs;
the alerts the advisor confirmed move from "to confirm" to "confirmed". letter.json
records every decision in effect (audit trail), including what step 4 left out.
"""

import json
from collections.abc import Callable
from dataclasses import asdict
from datetime import date
from pathlib import Path

from pydantic import ValidationError

from src import config
from src import format_br as br
from src.decisions import unknown_names
from src.files import read_json, read_yaml
from src.letter.brief import brief
from src.letter.compose import compose, plain_text
from src.letter.facts import LetterContext, build_context
from src.letter.letter_checks import check_text
from src.letter.letter_schema import SECTIONS, Letter
from src.llm import rivet
from src.llm.checked_call import StepRejected, call_with_checks, llm_summary, retry_feedback
from src.paths import ROOT
from src.qa.check import Check, save_step_result
from src.research.macro_schema import MacroView

GRAPH = "write_letter"
RETRY_ADVICE = "Rewrite only the sentences needed to pass them, and keep the rest."

Assemble = Callable[[Letter], list[dict]]


class LetterRejected(StepRejected):
    """The letter failed its checks twice."""

    step = "letter"


def response_schema() -> dict:
    """JSON schema sent to the model to force this exact structure."""
    return Letter.model_json_schema()


def feedback(previous: dict | None, failures: list[Check]) -> str:
    """Text for the graph's 'feedback' input; see checked_call.retry_feedback."""
    return retry_feedback(previous, failures, "letter", RETRY_ADVICE)


def run_all_checks(answer: dict, ctx: LetterContext, assemble: Assemble) -> tuple[Letter | None, list[Check]]:
    """Schema first; then every check on the letter exactly as the client will read it."""
    try:
        letter = Letter.model_validate(answer)
    except ValidationError as error:
        return None, [Check("answer fits the schema", False, str(error)[:500])]
    written = {s: getattr(letter, s) for s in SECTIONS}
    full_text = plain_text(assemble(letter))
    return letter, [Check("answer fits the schema", True, "ok")] + check_text(full_text, written, ctx)


def prepare(
    out_dir: Path, macro: MacroView | None, advisor_note: str = ""
) -> tuple[LetterContext, dict, Assemble, dict]:
    """Read the earlier steps' files and get everything the LLM call and the checks need.

    Returns:
        (context for the checks, the graph's inputs, the function that puts a
        letter together, the metrics).
    """
    portfolio, metrics, candidates, plan = (
        read_json(out_dir / name)
        for name in ("portfolio.json", "metrics.json", "candidates.json", "recommendations.json")
    )
    letter_config = config.load_letter_config()
    profile = read_yaml(ROOT / candidates["profile"]["rules_file"])
    master = config.load_asset_master()
    ctx = build_context(
        portfolio,
        metrics,
        candidates,
        plan,
        macro,
        master,
        config.load_universe(),
        legal_notice=letter_config["legal_notice"],
        glossary=letter_config["glossary"],
    )
    hidden = {h["asset"] for h in ctx.hidden}
    reference_day = br.day(date.fromisoformat(metrics["reference_date"]))

    def assemble(letter: Letter) -> list[dict]:
        """The whole letter for this client: code's fixed parts around the LLM's paragraphs."""
        return compose(
            letter, letter_config, ctx.client_first_name, ctx.advisor_name, reference_day, plan, metrics, macro, hidden
        )

    inputs = {
        "brief": json.dumps(
            brief(ctx, metrics, candidates, plan, macro, profile, advisor_note), ensure_ascii=False, indent=1
        ),
        "response_schema": response_schema(),
    }
    return ctx, inputs, assemble, metrics


def write_and_check(
    ctx: LetterContext,
    inputs: dict,
    assemble: Assemble,
    cache_file: Path,
    refresh: bool = False,
    project_file: Path = rivet.PROJECT_FILE,
) -> tuple[dict, Letter | None, list[Check]]:
    """Ask the LLM for the letter (or reuse the cache) and check it.

    Returns:
        (record saved in the cache, parsed letter or None, checks).
    """
    return call_with_checks(
        GRAPH,
        inputs,
        "letter",
        lambda answer: run_all_checks(answer, ctx, assemble),
        feedback,
        cache_file,
        refresh,
        project_file,
    )


def advisor_alerts(metrics: dict, confirmed: tuple[str, ...]) -> dict:
    """The alerts to check before sending, split into those the advisor confirmed and those still to confirm.

    An entry of advisor.yaml's 'confirmed' names an alert by its id, or by its code (all alerts of that code).

    Raises:
        DecisionError: an entry names no alert of this letter.
    """
    alerts = [a for a in metrics["alerts"] if a["severity"] == "review"]
    unknown_names(confirmed, sorted({a["id"] for a in alerts} | {a["code"] for a in alerts}), "confirmed")
    done = [a for a in alerts if a["id"] in confirmed or a["code"] in confirmed]
    return {
        "to_confirm": [{"id": a["id"], "message": a["message"]} for a in alerts if a not in done],
        "confirmed": [{"id": a["id"], "message": a["message"]} for a in done],
    }


def letter_result(
    letter: Letter,
    checks: list[Check],
    record: dict,
    ctx: LetterContext,
    assemble: Assemble,
    metrics: dict,
    advisor: dict,
) -> dict:
    """letter.json: the letter as blocks and as text, its checks, the alerts and the advisor's decisions."""
    blocks = assemble(letter)
    text = plain_text(blocks)
    return {
        "reference_date": metrics["reference_date"],
        "llm": llm_summary(record),
        "checks": {"passed": len(checks), "failed": 0, "details": [c.as_dict() for c in checks]},
        "words": {
            "written_by_llm": len("\n".join(getattr(letter, s) for s in SECTIONS).split()),
            "whole_letter": len(text.split()),
        },
        "blocks": blocks,
        "text": text,
        # For the advisor, not the client: what to check before sending, and what they decided.
        "alerts": advisor["alerts"],
        "advisor": advisor["decisions"],
        "talk_points": advisor["talk_points"],
        "facts": [asdict(f) for f in ctx.facts],
    }


def build_letter(
    out_dir: Path,
    macro: MacroView | None,
    refresh: bool = False,
    project_file: Path = rivet.PROJECT_FILE,
    advisor_note: str = "",
    confirmed: tuple[str, ...] = (),
) -> Path:
    """Write out_dir/letter.json and letter.txt.

    Args:
        out_dir: the client's output folder for the month, with the earlier steps' files.
        macro: the month's macro view (None if there is none).
        refresh: ask the LLM again even if a cached answer exists.
        project_file: another Rivet project, only in evaluations.
        advisor_note: the advisor's note on wording (advisor.yaml), for the LLM.
        confirmed: alerts the advisor already checked (advisor.yaml).

    Raises:
        LetterRejected: the letter failed its checks twice (letter_rejected.json says which).
        DecisionError: 'confirmed' names an alert this letter does not have.
    """
    ctx, inputs, assemble, metrics = prepare(out_dir, macro, advisor_note)
    advisor = {
        "alerts": advisor_alerts(metrics, confirmed),
        "decisions": {
            **read_json(out_dir / "candidates.json").get("advisor", {"removed": [], "kept": []}),
            "confirmed": list(confirmed),
            "note": advisor_note,
        },
        "talk_points": json.loads(inputs["brief"])["talk_points"],  # what the letter was asked to bring up
    }
    record, letter, checks = write_and_check(ctx, inputs, assemble, out_dir / "letter_llm.json", refresh, project_file)
    passed = all(c.passed for c in checks)
    result = letter_result(letter, checks, record, ctx, assemble, metrics, advisor) if passed else {}
    out = save_step_result(out_dir / "letter.json", result, checks, {"answer": record["answer"]}, LetterRejected)
    (out_dir / "letter.txt").write_text(result["text"], encoding="utf-8")
    return out
