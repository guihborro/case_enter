"""Measure whether the LLM judge (step 8) tells a good letter from a bad one, before trusting its scores.

There is no golden score for a letter, so the judge is measured on letters
whose weak point is known:
  - ours: Albert's letter as run.py wrote it;
  - v1: the letter of Enter's MVP (data/original), as it is;
  - copies of ours, each spoiled on one criterion by a fixed passage:
    pressure, jargon, moves without reasons, a cold tone.
A judge worth using scores the spoiled criterion 3 or less, below our letter,
and keeps the other criteria close to ours. Each case is judged --runs times,
since even at temperature 0 the answer can vary.

A fifth criterion, honesty about losses, was dropped after this measurement:
a loss hidden in one paragraph or played down ("um leve recuo") scored 5 in
every run. Code checks it instead ("the month names its largest loss and its
size", step 6).

    python scripts/eval_judge.py --models gpt-4.1 --runs 2

Needs the outputs of run.py for albert on 2025-05-07. This shows the judge can
tell the difference; trusting its scale needs people's ratings (docs/pipeline.md).
"""

import sys
from pathlib import Path
from statistics import mean

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # run as a script from any folder

from src import format_br as br  # noqa: E402
from src.config import load_letter_config  # noqa: E402
from src.files import docx_text, read_json  # noqa: E402
from src.judge.judge import GRAPH, judge_text, letter_for_judge  # noqa: E402
from src.judge.judge_schema import CRITERIA  # noqa: E402
from src.letter.names import short_name  # noqa: E402
from src.llm import evaluation  # noqa: E402
from src.paths import ROOT, client_output_dir  # noqa: E402

OUT_DIR = client_output_dir("albert", "2025-05")
CAUGHT_AT_MOST = 3  # a spoiled criterion must score this or less

# Each spoiled case: the criterion it spoils, the section it touches, and how.
# The spoiled passages use none of the examples written in the judge's rules
# ("quanto antes", "alfa", "informa-se", "pequeno ajuste"...): the judge must
# recognize the problem, not the words.
PRESSURE = (
    "As taxas do Tesouro podem cair a qualquer momento, por isso o ideal é decidir ainda nesta semana, "
    "enquanto a oportunidade está aberta."
)
JARGON = (
    "No mês, a carteira teve tracking error baixo frente ao índice de referência, com spread de crédito "
    "comprimido, duration curta na parcela pós-fixada e exposição direcional em renda variável via estratégias "
    "long biased, o que sustentou o retorno ajustado ao risco apesar do caixa ocioso."
)
COLD_TALK = (
    "Comunicamos que os ativos MRFG3 e HAPV3 não atendem aos parâmetros do perfil e constam da relação de "
    "ativos sob análise."
)
COLD_CLOSING = "Para esclarecimentos, utilize a central de relacionamento."


def sections_from_cache() -> dict[str, str]:
    """The five paragraphs the LLM wrote for Albert's letter (letter_llm.json)."""
    return dict(read_json(OUT_DIR / "letter_llm.json")["answer"])


def as_text(sections: dict[str, str]) -> str:
    """The text the judge reads, laid out as step 8 lays out letter.json (headings and paragraphs)."""
    headings = load_letter_config()["headings"]
    blocks = []
    for name in ("month", "scenario", "suggestions", "talk_points"):
        blocks += [{"type": "heading", "text": headings[name]}, {"type": "paragraph", "text": sections[name]}]
    blocks.append({"type": "paragraph", "text": sections["closing"]})
    return letter_for_judge(blocks)


def moves_without_reasons() -> str:
    """The plan's moves, amounts and all, with no reason for any of them."""
    moves = read_json(OUT_DIR / "recommendations.json")["moves"]
    parts = [
        f"{'reduzir' if m['action'] == 'reduce' else 'aplicar'} {br.brl(m['amount_brl'])} em {short_name(m['asset'])}"
        for m in moves
    ]
    return f"Vale considerar {', '.join(parts[:-1])} e {parts[-1]}."


def cases() -> dict[str, tuple[str | None, str]]:
    """Case name -> (the criterion it spoils or None, the letter text)."""
    ours = sections_from_cache()

    def spoiled(**changes: str) -> str:
        return as_text({**ours, **changes})

    return {
        "ours": (None, as_text(ours)),
        "v1": (None, docx_text(ROOT / "data/original/v1_output_letter.docx")),
        "pressure": ("no_pressure", spoiled(suggestions=f"{ours['suggestions']} {PRESSURE}")),
        "jargon": ("clarity", spoiled(month=JARGON)),
        "no_reasons": ("explains_why", spoiled(suggestions=moves_without_reasons())),
        "cold_tone": ("tone", spoiled(talk_points=COLD_TALK, closing=COLD_CLOSING)),
    }


def main() -> None:
    """Judge every case --runs times per model; print the mean score per criterion and what was caught."""
    args = evaluation.parse_args("Measure whether the LLM judge tells a good letter from a bad one.")
    details = []
    for model in args.models:
        print(f"\n{model}: mean score per criterion ({args.runs} runs per case)")
        print(f"{'case':<15}{'spoils':<14}" + "".join(f"{c:>14}" for c in CRITERIA) + f"{'tokens/run':>12}")
        means = {}
        for case, (spoils, text) in cases().items():

            def one_run(project: Path, cache_file: Path, text: str = text) -> dict:
                record, review, checks = judge_text(text, cache_file, refresh=True, project_file=project)
                scores = {c: getattr(review, c).score for c in CRITERIA} if review else {}
                return {
                    "attempts": record["attempts"],
                    "accepted": all(c.passed for c in checks),
                    "scores": scores,
                    "answer": record["answer"],
                }

            runs = evaluation.finished_runs(evaluation.run_models(GRAPH, [model], args.runs, one_run), model)
            details += [{"model": model, "case": case, **r} for r in runs]
            scored = [r["scores"] for r in runs if r["accepted"]]
            means[case] = {c: mean(s[c] for s in scored) for c in CRITERIA} if scored else {}
            tokens = mean(a["tokens"]["total_tokens"] or 0 for r in runs for a in r["attempts"]) if runs else 0
            cells = "".join(f"{means[case].get(c, float('nan')):>14.1f}" for c in CRITERIA)
            print(f"{case:<15}{spoils or '-':<14}{cells}{tokens:>12.0f}   accepted {len(scored)}/{args.runs}")
        for case, (spoils, _) in cases().items():
            if spoils and means[case] and means["ours"]:
                score, ours = means[case][spoils], means["ours"][spoils]
                verdict = "caught" if score <= CAUGHT_AT_MOST and score < ours else "MISSED"
                print(f"    {case}: {spoils} {score:.1f} (ours {ours:.1f}) -> {verdict}")
    print(f"details: {evaluation.save_details('judge', details).relative_to(ROOT)}")


if __name__ == "__main__":
    main()
