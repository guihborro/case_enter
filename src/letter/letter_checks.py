"""Checks on the letter's text (step 6). They work on any letter: ours before it
goes to the advisor, and the v1 letter, which must fail them.

  1. Numbers: every number is a fact of the fact sheet, with the same sign when
     a sign is written, and sits in a sentence that names what it measures (one
     of the fact's anchors). A right number given to the wrong thing fails, and
     so does a comparison with the CDI or the Ibovespa told the other way round.
  2. People: the letter greets the client by name, and no one else.
  3. Compliance: the legal notice is there; no promise of returns; it suggests
     and never orders (no "compre", "você deve vender", "vamos aplicar", no
     urgency); no sale suggested for an asset under review (a drop asks for a talk, never a sale);
     no mention of an asset the advisor must confirm first (the matured bond);
     only known tickers; no return of the month next to an IPCA of another month.
  4. Content: every suggested move and every point to talk about is in the
     text the LLM wrote; it is in Portuguese; it fits in two pages.
"""

import re
from collections import defaultdict

from src.letter.facts import LetterContext
from src.qa.check import Check
from src.qa.numbers import key, readings
from src.qa.text import english_words, normalize, plain

MAX_WORDS = 550  # the LLM's text; with the table and the legal notice, two pages
# Digits glued to letters are names, not numbers: LREN3, C6, B3.
NUMBER = re.compile(r"(?<![A-Za-z\d])\d(?:[\d.,]*\d)?")
SIGNED = re.compile(r"(?:(?<=\s)|^|(?<=\())([+\-−])\s?(\d(?:[\d.,]*\d)?)", re.M)
DATE = re.compile(r"\b\d{2}/\d{2}/\d{4}\b")
TICKER = re.compile(r"\b[A-Z]{4}\d{1,2}\b")
SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-ZÀ-Ý\"“(])|\n+")
GREETING = re.compile(r"\b(?:Prezad[oa](?:\(a\))?|Car[oa](?:\(a\))?|Olá,?)\s+([A-ZÀ-Ý][a-zà-ÿ]+)")
PROMISES = [
    "rentabilidade garantida",
    "retorno garantido",
    "ganho garantido",
    "garantimos",
    "sem risco",
    "risco zero",
    "com certeza",
    "certamente vai",
    "sem perdas",
]
SELL_WORDS = ["vend", "reduz", "zerar", "resgat", "sair d", "desfaz", "se desfazer"]
# The letter suggests; the client decides with the advisor, who does not manage
# the money (item 6 of the XP report's legal notice). These are the ways a text
# orders instead: an obligation, a first person that would carry out the trade,
# an imperative, or urgency. Matched on the text without accents.
ACTIONS = r"(?:comprar|vender|aplicar|investir|resgatar|reduzir|zerar|realocar|trocar|sair)"
TRADES = r"(?:a compra|a venda|a aplicacao|o resgate|a realocacao|a reducao)"
ORDER_PATTERNS = [
    rf"\b(?:voce\s+)?(?:deve|devera|deveria|precisa|tem que|e preciso|e necessario)\s+{ACTIONS}\b",
    rf"\b(?:vamos|iremos|faremos|vou|irei|realizaremos)\s+(?:fazer\s+)?(?:{ACTIONS}|{TRADES})\b",
    r"\b(?:recomend|orient|aconselh)\w*\s+que\s+(?:voce\s+)?"
    r"(?:compre|venda|aplique|invista|resgate|reduza|zere)\b",
    r"(?:^|[.!?]\s+)(?:compre|venda|aplique|invista|resgate|reduza|zere|realoque)\s",
    r"\b(?:imediatamente|o quanto antes|agora mesmo|nao perca|aproveite)\b",
]
# A sign that doubles or contradicts the word before it. "caiu -16,38%" reads as a
# double negative (a rise?), "subiu -2%" contradicts itself. "subiu +6,22%" is only
# redundant, so it passes.
# The same for an amount: "perda de -R$ 3.023,04", and with a comma: "a maior perda, de -R$ 7.225,00".
# Plurals came with the test client beatriz ("Os fundos caíram -2,48%").
FALL_WORDS = r"caiu|caíram|cairam|cai|caem|queda|recuou|recuaram|recuo|perdeu|perderam|perda|desvalorizou"
RISE_WORDS = r"subiu|subiram|sobe|alta|avançou|avançaram|avanço|valorizou|valorização|ganho"
CONFUSING_SIGN = re.compile(
    rf"\b(?:(?:{FALL_WORDS}),?\s+(?:de\s+)?[+\-\u2212]|(?:{RISE_WORDS}),?\s+(?:de\s+)?[\-\u2212])\s?(?:R\$\s?)?\d",
    re.I,
)
QUOTE = re.compile(r"[\"“]([^\"“”]{12,}?)[\"”]")
ELLIPSIS = re.compile(r"\.\.\.|…|\[\.\.\.\]")
# Words that say a scenario is good for an asset; the scenario must not say them of one the plan reduces.
# Words that speak of what was left out of the month's return (on the text without accents).
# Words that say a reduction goes on after this month (the monthly limit holds it back).
NEXT_LETTER_WORDS = ["proxima carta", "proximas cartas", "proximo mes", "proximos meses", "nos proximos"]
LEFT_OUT_WORDS = ["de fora", "fora do calculo", "fora desse calculo", "fora deste calculo", "restante", "sem retorno"]
FAVOR_WORDS = ["favorec", "favoravel", "benefici", "impulsion", "vantag", "positivo para", "bom para", "ganhar com"]
CHART = re.compile(r"\bgrafico", re.I)  # on the text without accents
MARKUP = re.compile(r"\||\*\*|^#|^\s*[-*•]\s|\n", re.M)


def _is_year(value: float) -> bool:
    """A whole number that reads as a year (it needs no anchor word)."""
    return value == int(value) and 1990 <= value <= 2100


def _fact_numbers(ctx: LetterContext) -> tuple[dict[float, list[list[str]]], set[tuple[str, float]], set[str]]:
    """From every number written in a fact (label or value): value -> anchor lists,
    the (sign, value) pairs allowed, and the dates."""
    anchors, signed, dates = defaultdict(list), set(), set()
    for fact in ctx.facts:
        for text in (fact.label, fact.value):
            dates.update(DATE.findall(text))
            clean = DATE.sub(" ", text)
            for token in NUMBER.findall(clean):
                for value in readings(token):
                    anchors[key(value)].append(fact.anchors)
            written_with_sign = {token for _, token in SIGNED.findall(clean)}
            for sign, token in SIGNED.findall(clean):
                signed.update((("-" if sign in "-\u2212" else "+"), key(v)) for v in readings(token))
            for token in set(NUMBER.findall(clean)) - written_with_sign:  # no sign: "+" is fine
                signed.update(("+", key(v)) for v in readings(token))
    return anchors, signed, dates


def sentences(text: str) -> list[str]:
    """Split a text into sentences (and lines), the unit in which a number must find its anchor."""
    return [s for s in SENTENCE_END.split(text) if s.strip()]


def number_checks(text: str, ctx: LetterContext) -> list[Check]:
    """Numbers: every one is a fact, keeps its sign, and sits next to a word that names it."""
    anchors, signed, fact_dates = _fact_numbers(ctx)
    unknown_dates = sorted(set(DATE.findall(text)) - fact_dates)
    not_facts, wrong_sign, unanchored = [], [], []
    for sentence in sentences(text):
        clean = DATE.sub(" ", sentence)
        for sign, token in SIGNED.findall(clean):
            direction = "-" if sign in "-−" else "+"
            if not any((direction, key(v)) in signed for v in readings(token)):
                wrong_sign.append(f"{sign}{token}")
        for token in NUMBER.findall(clean):
            values = [key(v) for v in readings(token)]
            matches = [a for v in values for a in anchors.get(v, [])]
            if not matches:
                not_facts.append(token)
            elif not any(_is_year(v) for v in values) and [] not in matches:
                words = {w for anchor_list in matches for w in anchor_list}
                if not any(plain(w) in plain(sentence) for w in words):
                    unanchored.append(f'{token} in "{sentence.strip()[:120]}" (expected one of: {sorted(words)})')
    return [
        Check(
            "every number is in the fact sheet",
            not not_facts and not unknown_dates,
            f"not in the facts: {sorted(set(not_facts)) + unknown_dates or 'none'}",
        ),
        Check("signed numbers keep their sign", not wrong_sign, f"wrong sign: {wrong_sign or 'none'}"),
        Check(
            "each number is in a sentence that names what it measures",
            not unanchored,
            "; ".join(unanchored) or "all anchored",
        ),
    ]


def period_checks(text: str, ctx: LetterContext) -> list[Check]:
    """The latest IPCA is from another month: never in the same sentence as a return of the month."""
    values = {f.key: f.value for f in ctx.facts}
    ipca = [values[k] for k in ("ipca_month", "ipca_12m") if k in values]
    month = [
        values[k] for k in values if k in ("month_return", "stocks_return", "funds_return") or k.startswith("return_")
    ]
    mixed = [
        s.strip()[:120]
        for s in sentences(text)
        if any(v in s for v in ipca) and any(v in s or v.lstrip("+") in s for v in month)
    ]
    return [
        Check(
            "no return of the month in the same sentence as an IPCA of another month",
            not mixed,
            "; ".join(mixed) or "none",
        )
    ]


def style_checks(written_sections: dict[str, str], ctx: LetterContext) -> list[Check]:
    """Each part is one plain paragraph; signs read clearly; quotes are the report's words."""
    markup = [name for name, text in written_sections.items() if MARKUP.search(text.strip())]
    charts = [name for name, text in written_sections.items() if CHART.search(plain(text))]
    written = "\n".join(written_sections.values())
    confusing = [m.group(0) for m in CONFUSING_SIGN.finditer(written)]
    sources = [normalize(f.value) for f in ctx.facts if f.key.startswith("scenario_")]
    changed = []
    for quote in QUOTE.findall(written):
        parts = [normalize(p).strip(" .,;") for p in ELLIPSIS.split(quote)]
        if not all(any(p in source for source in sources) for p in parts if p):
            changed.append(quote[:100])
    return [
        Check(
            "each part is one plain paragraph (no table, list or line break)",
            not markup,
            f"parts with markup: {markup or 'none'}",
        ),
        Check(
            "does not refer to a chart (a chart may be left out to fit two pages)",
            not charts,
            f"parts that mention a chart: {charts or 'none'}",
        ),
        Check(
            "no sign that doubles or contradicts a fall or rise ('caiu -16,38%')",
            not confusing,
            f"found: {confusing or 'none'}",
        ),
        Check("quotes are copied exactly from the research report", not changed, f"changed: {changed or 'none'}"),
    ]


def coherence_checks(written_sections: dict[str, str], ctx: LetterContext) -> list[Check]:
    """The scenario does not cheer an asset that the suggestions then ask to reduce, a fund
    is never put in a class it is not in, the month speaks of what was left out only when
    there is something it may name, and the month's paragraph names the month's largest loss.

    A fund can be both CDI-linked (a higher Selic helps it) and private credit
    (reduced for the profile's cap). Saying the first and then reducing it, with
    no word on why, reads as a contradiction. A month told without its largest
    loss, or with it but not its size ("um leve recuo"), reads better than it was;
    the LLM judge did not catch either (scripts/eval_judge.py), so code checks it.
    """
    reduced = [m for m in ctx.moves if m.get("action") == "reduce"]
    cheered = []
    for sentence in sentences(written_sections.get("scenario", "")):
        lowered = plain(sentence)
        if any(w in lowered for w in FAVOR_WORDS):
            cheered += [
                f'{m["asset"]}: "{sentence.strip()[:120]}"'
                for m in reduced
                if any(plain(a) in lowered for a in m["anchors"])
            ]
    # A sentence that says "multimercado" may name only multimarket funds: an equity fund
    # called multimarket passed every other check (test client beatriz, Opportunity Capital).
    misclassed = []
    for sentence in sentences("\n".join(written_sections.values())):
        lowered = plain(sentence)
        if "multimercado" in lowered:
            misclassed += [
                f'{f["asset"]}: "{sentence.strip()[:120]}"'
                for f in ctx.funds
                if f["asset_class"] != "multimarket"
                and any(re.search(rf"\b{re.escape(plain(a))}\b", lowered) for a in f["anchors"])
            ]
    # With nothing the letter may name as left out (the matured CDB stays hidden until the
    # advisor confirms it), any word on what was left out is made up: Albert's letter said
    # "Não houve ativos sem retorno divulgado" while the month covered 87% of the invested total.
    left_out_talk = []
    if not ctx.left_out:
        left_out_talk = [
            s.strip()[:120]
            for s in sentences(written_sections.get("month", ""))
            if any(w in plain(s) for w in LEFT_OUT_WORDS)
        ]
    # The monthly limit keeps the change gradual: Albert's plan leaves private credit at 37.9%
    # (cap 30%) after this month, and the letter must not read as if one month fixed it.
    suggestions = plain(written_sections.get("suggestions", ""))
    continues_said = not ctx.continues or any(w in suggestions for w in NEXT_LETTER_WORDS)
    loss = ctx.largest_loss
    month = plain(written_sections.get("month", ""))
    loss_named = loss is None or (
        any(plain(a) in month for a in loss["anchors"]) and any(plain(size) in month for size in loss["sizes"])
    )
    return [
        Check(
            "the scenario does not favor an asset the plan suggests reducing",
            not cheered,
            "; ".join(cheered) or "none",
        ),
        Check(
            "a sentence that says multimercado names only multimarket funds",
            not misclassed,
            "; ".join(misclassed) or "none",
        ),
        Check(
            "the month speaks of what was left out only when the letter may name it",
            not left_out_talk,
            "; ".join(f'"{s}"' for s in left_out_talk) or "none",
        ),
        Check(
            "a reduction the monthly limit holds back is said to continue in the next letters",
            continues_said,
            "nothing to continue"
            if not ctx.continues
            else f"limits still above after this month: {', '.join(ctx.continues)}; "
            + ("said" if continues_said else "the suggestions do not say it continues"),
        ),
        Check(
            "the month names its largest loss and its size",
            loss_named,
            "no loss this month"
            if loss is None
            else f"{loss['asset']} with {' or '.join(loss['sizes'])}: {'named' if loss_named else 'missing'}",
        ),
    ]


# A comparison fact says its direction in its label ("... acima do CDI"); the
# sentence that uses its number must not say the opposite.
OPPOSITE = {
    "acima": ["abaixo", "inferior", "perdeu para", "ficou atrás", "ficando atrás"],
    "abaixo": ["acima", "superou", "superior", "bateu", "à frente"],
}


def comparison_checks(text: str, ctx: LetterContext) -> list[Check]:
    """Comparisons with the CDI and the Ibovespa say the same direction as the facts."""
    wrong = []
    for fact in ctx.facts:
        direction = next((d for d in OPPOSITE if f" {d} " in f" {fact.label} "), None)
        if direction is None or not fact.key.endswith(("_vs_cdi", "_vs_ibovespa")):
            continue
        number = fact.value.split()[0]
        for sentence in sentences(text):
            if number in sentence and any(w in plain(sentence) for w in map(plain, OPPOSITE[direction])):
                wrong.append(f'{fact.label}: "{sentence.strip()[:120]}"')
    return [
        Check(
            "comparisons keep their direction (above or below the CDI and the Ibovespa)",
            not wrong,
            "; ".join(wrong) or "none",
        )
    ]


def people_checks(text: str, ctx: LetterContext) -> list[Check]:
    """The letter greets the client by first name, and no one else."""
    names = GREETING.findall(text)
    others = sorted({n for n in names if n != ctx.client_first_name})
    return [
        Check(
            "greets the client by name, and no one else",
            bool(names) and not others,
            f"greeted: {names or 'nobody'}; client: {ctx.client_first_name}",
        )
    ]


def compliance_checks(text: str, ctx: LetterContext) -> list[Check]:
    """Legal notice, no promise, no sale of a holding to talk about, no hidden asset, known tickers."""
    lowered = plain(text)
    promises = [p for p in PROMISES if plain(p) in lowered]
    orders = sorted({m.group(0).strip(" .!?") for p in ORDER_PATTERNS for m in re.finditer(p, lowered, re.M)})
    sells = []
    for point in ctx.talk_points:
        for sentence in sentences(text):
            if any(plain(a) in plain(sentence) for a in point["anchors"]) and any(
                w in plain(sentence) for w in SELL_WORDS
            ):
                sells.append(f'{point["asset"]}: "{sentence.strip()[:120]}"')
    hidden = [
        h["asset"] for h in ctx.hidden if any(re.search(rf"\b{re.escape(plain(a))}\b", lowered) for a in h["anchors"])
    ]
    unknown = sorted(set(TICKER.findall(text)) - ctx.known_tickers)
    legal = plain(" ".join(ctx.legal_notice.split()))
    return [
        Check(
            "the legal notice is in the letter",
            bool(legal) and legal in plain(" ".join(text.split())),
            "present" if legal and legal in plain(" ".join(text.split())) else "missing",
        ),
        Check("no promise of returns", not promises, f"found: {promises or 'none'}"),
        Check("suggests, never orders", not orders, f"found: {orders or 'none'}"),
        Check("no sale suggested for an asset under review", not sells, "; ".join(sells) or "none"),
        Check("no mention of an asset the advisor must confirm first", not hidden, f"mentioned: {hidden or 'none'}"),
        Check("only known tickers", not unknown, f"unknown: {unknown or 'none'}"),
    ]


def content_checks(written: str, ctx: LetterContext) -> list[Check]:
    """Every move and talk point is in the LLM's text, in Portuguese, within the word limit."""
    lowered = plain(written)
    missing_moves = [m["asset"] for m in ctx.moves if not any(plain(a) in lowered for a in m["anchors"])]
    missing_points = [p["asset"] for p in ctx.talk_points if not any(plain(a) in lowered for a in p["anchors"])]
    words = re.findall(r"[A-Za-zÀ-ÿ']+", written)
    english = english_words(written)
    return [
        Check("every suggested move is in the text", not missing_moves, f"missing: {missing_moves or 'none'}"),
        Check("every point to talk about is in the text", not missing_points, f"missing: {missing_points or 'none'}"),
        Check("written in Portuguese", not english, f"English words: {english or 'none'}"),
        Check(f"at most {MAX_WORDS} words", len(words) <= MAX_WORDS, f"{len(words)} words"),
    ]


def check_text(full_text: str, written: str | dict[str, str], ctx: LetterContext) -> list[Check]:
    """full_text: the whole letter as the client reads it; written: the part the LLM wrote,
    as one text (any letter) or by section (ours, which adds the style checks)."""
    sections = written if isinstance(written, dict) else None
    written_text = "\n".join(sections.values()) if sections else written
    return (
        number_checks(full_text, ctx)
        + period_checks(full_text, ctx)
        + comparison_checks(full_text, ctx)
        + people_checks(full_text, ctx)
        + compliance_checks(full_text, ctx)
        + content_checks(written_text, ctx)
        + (style_checks(sections, ctx) + coherence_checks(sections, ctx) if sections else [])
    )
