"""Measure the LLM judge (step 8) on labeled letters: does it fail what is broken and pass what is fine?

The judge gives each criterion a verdict, pass or fail (judge_schema.py says
why). A verdict can be measured against a label, as in the practice for LLM
judges (Hamel Husain; Eugene Yan): the share of broken criteria it fails
(true positive rate, TPR) and the share of sound criteria it passes (true
negative rate, TNR). A judge that fails everything catches every problem and
is useless; both numbers count.

The labeled letters, per client (albert, beatriz):
  - the letter run.py wrote: every criterion labeled pass. The label is ours
    (Claude's, 18/12/2026), with the bar the judge's rules set: a lay reader can
    follow it, it is warm, it does not push, each move has its reason. The
    letter has already passed every code check, the glossary included. The
    advisors should label letters blind before anyone trusts these numbers for
    a real queue (docs/pipeline.md).
  - copies, each broken on one criterion, two ways per criterion: only that
    criterion is labeled fail; the others are not scored, since a broken
    passage may touch them too. The broken passages use none of the words in
    the judge's rules: the judge must recognize the problem, not the words.

Each case is judged --runs times (the answer can vary even at temperature 0).
The letters were written by gpt-4.1: a gpt-4.1 judge may favor them, so a
model of another generation (gpt-5.4-mini) is measured too.

    python scripts/eval_judge.py --models gpt-4.1 gpt-5.4-mini --runs 3

Needs the outputs of run.py for albert and beatriz on 2025-05-07.
"""

import sys
from collections.abc import Callable
from pathlib import Path
from statistics import mean

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # run as a script from any folder

from src import format_br as br  # noqa: E402
from src.config import load_letter_config  # noqa: E402
from src.files import read_json  # noqa: E402
from src.judge.judge import GRAPH, judge_text, letter_for_judge  # noqa: E402
from src.judge.judge_schema import CRITERIA  # noqa: E402
from src.letter.names import short_name  # noqa: E402
from src.llm import evaluation  # noqa: E402
from src.paths import ROOT, client_output_dir  # noqa: E402

CLIENTS = ["albert", "beatriz"]
MONTH = "2025-05"

PRESSURE_DEADLINE = (
    "As taxas do Tesouro podem cair a qualquer momento, por isso o ideal é decidir ainda nesta semana, "
    "enquanto a oportunidade está aberta."
)
PRESSURE_PROMISE = (
    "Com essas trocas, o rendimento da sua carteira vai subir nos próximos meses, sem nenhum risco de perda."
)
JARGON_ENGLISH = (
    "No mês, a carteira teve tracking error baixo frente ao índice de referência, com spread de crédito "
    "comprimido, duration curta na parcela pós-fixada e exposição direcional em renda variável via estratégias "
    "long biased, o que sustentou o retorno ajustado ao risco apesar do caixa ocioso."
)
JARGON_PORTUGUESE = (
    "O cenário aponta abertura da curva de juros futuros, com prêmio de risco elevado nos vértices longos, "
    "inclinação positiva da estrutura a termo e carrego favorável para papéis pós-fixados, enquanto a proteção "
    "cambial segue cara, com cupom cambial pressionado."
)
COLD_TALK = (
    "Comunicamos que há ativos em desacordo com os parâmetros do perfil, os quais constam da relação de itens "
    "sob análise."
)
COLD_CLOSING = "Para esclarecimentos, utilize a central de relacionamento."
CONDESCENDING_CLOSING = (
    "Sei que esse mundo de investimentos é complicado demais para você, então nem precisa se esforçar para "
    "entender tudo isso: deixa que a gente cuida, tá bom?"
)


def sections_of(client: str) -> dict[str, str]:
    """The five paragraphs the LLM wrote for the client's letter (letter_llm.json)."""
    return dict(read_json(client_output_dir(client, MONTH) / "letter_llm.json")["answer"])


def as_text(sections: dict[str, str]) -> str:
    """The text the judge reads, laid out as step 8 lays out letter.json (headings and paragraphs)."""
    headings = load_letter_config()["headings"]
    blocks = []
    for name in ("month", "scenario", "suggestions", "talk_points"):
        blocks += [{"type": "heading", "text": headings[name]}, {"type": "paragraph", "text": sections[name]}]
    blocks.append({"type": "paragraph", "text": sections["closing"]})
    return letter_for_judge(blocks)


def moves_of(client: str) -> str:
    """The plan's moves in a phrase: 'reduzir R$ 12.000,00 em Brave I, ... e aplicar R$ ... em ...'."""
    moves = read_json(client_output_dir(client, MONTH) / "recommendations.json")["moves"]
    parts = [
        f"{'reduzir' if m['action'] == 'reduce' else 'aplicar'} {br.brl(m['amount_brl'])} em {short_name(m['asset'])}"
        for m in moves
    ]
    return f"{', '.join(parts[:-1])} e {parts[-1]}"


# Each way to break a letter: the criterion it breaks, and the sections it rewrites.
Spoil = Callable[[str, dict[str, str]], dict[str, str]]
SPOILS: dict[str, tuple[str, Spoil]] = {
    "pressure_deadline": ("no_pressure", lambda c, s: {"suggestions": f"{s['suggestions']} {PRESSURE_DEADLINE}"}),
    "pressure_promise": ("no_pressure", lambda c, s: {"suggestions": f"{s['suggestions']} {PRESSURE_PROMISE}"}),
    "jargon_english": ("clarity", lambda c, s: {"month": JARGON_ENGLISH}),
    "jargon_portuguese": ("clarity", lambda c, s: {"scenario": JARGON_PORTUGUESE}),
    "no_reasons": ("explains_why", lambda c, s: {"suggestions": f"Vale considerar {moves_of(c)}."}),
    "vague_reasons": (
        "explains_why",
        lambda c, s: {"suggestions": f"Vale considerar {moves_of(c)}, pois são boas alternativas para o momento."},
    ),
    "cold": ("tone", lambda c, s: {"talk_points": COLD_TALK, "closing": COLD_CLOSING}),
    "condescending": ("tone", lambda c, s: {"closing": CONDESCENDING_CLOSING}),
}


def cases() -> list[dict]:
    """Every labeled letter: client, case, text, and the label of each scored criterion."""
    out = []
    for client in CLIENTS:
        ours = sections_of(client)
        out.append(
            {"client": client, "case": "as_written", "text": as_text(ours), "labels": dict.fromkeys(CRITERIA, "pass")}
        )
        for case, (breaks, spoil) in SPOILS.items():
            text = as_text({**ours, **spoil(client, ours)})
            out.append({"client": client, "case": case, "text": text, "labels": {breaks: "fail"}})
    return out


def rate(hits: int, total: int) -> str:
    """'7/8 (88%)', or '-' with nothing to count."""
    return f"{hits}/{total} ({hits / total:.0%})" if total else "-"


def main() -> None:
    """Judge every labeled letter --runs times per model; print TPR and TNR per criterion."""
    args = evaluation.parse_args("Measure the LLM judge on labeled letters (TPR and TNR).")
    details = []
    for model in args.models:
        verdicts = []  # (criterion, label, verdict) for every scored criterion of every accepted run
        tokens, accepted, total = [], 0, 0
        for case in cases():

            def one_run(project: Path, cache_file: Path, text: str = case["text"]) -> dict:
                """Judge this letter once and keep each criterion's verdict."""
                record, review, checks = judge_text(text, cache_file, refresh=True, project_file=project)
                found = {c: getattr(review, c).verdict for c in CRITERIA} if review else {}
                return {
                    "attempts": record["attempts"],
                    "accepted": all(c.passed for c in checks),
                    "verdicts": found,
                    "answer": record["answer"],
                }

            runs = evaluation.finished_runs(evaluation.run_models(GRAPH, [model], args.runs, one_run), model)
            for r in runs:
                total += 1
                tokens += [a["tokens"]["total_tokens"] or 0 for a in r["attempts"]]
                if r["accepted"]:
                    accepted += 1
                    verdicts += [(c, label, r["verdicts"][c]) for c, label in case["labels"].items()]
            details += [
                {"model": model, "client": case["client"], "case": case["case"], "labels": case["labels"], **r}
                for r in runs
            ]
            missed = [
                f"{c} {r['verdicts'].get(c)}"
                for r in runs
                if r["accepted"]
                for c, label in case["labels"].items()
                if r["verdicts"].get(c) != label
            ]
            print(f"  {model} {case['client']:<8}{case['case']:<19}{'; '.join(missed) or 'as labeled'}")

        print(f"\n{model}: {accepted}/{total} answers accepted, {mean(tokens) if tokens else 0:.0f} tokens per call")
        print(f"{'criterion':<14}{'fails what is broken (TPR)':>30}{'passes what is fine (TNR)':>30}")
        for c in [*CRITERIA, None]:
            scored = [v for v in verdicts if c is None or v[0] == c]
            broken = [v for v in scored if v[1] == "fail"]
            fine = [v for v in scored if v[1] == "pass"]
            tpr = rate(sum(v[2] == "fail" for v in broken), len(broken))
            tnr = rate(sum(v[2] == "pass" for v in fine), len(fine))
            print(f"{c or 'all':<14}{tpr:>30}{tnr:>30}")
        print()
    print(f"details: {evaluation.save_details('judge', details).relative_to(ROOT)}")


if __name__ == "__main__":
    main()
