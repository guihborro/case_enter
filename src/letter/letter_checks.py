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
  5. Plain words: the first time the text uses a market term of the glossary
     (config/letter.yaml), the same sentence explains it with the glossary's words.
"""

import re
from collections import defaultdict

from src.letter.facts import LetterContext
from src.qa.check import Check
from src.qa.numbers import key, readings
from src.qa.text import english_words, normalize, plain

# The LLM's text. 550 until 18/12/2026; the glossary's explanations add 60 to 90 words, and the
# PDF still had room (Albert's 2nd page ended 200 pt above the bottom). Two pages stay checked
# on the PDF itself (step 7), which leaves a chart out before it ever cuts text.
MAX_WORDS = 650
# Digits glued to letters are names, not numbers: LREN3, C6, B3.
NUMBER = re.compile(r"(?<![A-Za-z\d])\d(?:[\d.,]*\d)?")
SIGNED = re.compile(r"(?:(?<=\s)|^|(?<=\())([+\-−])\s?(\d(?:[\d.,]*\d)?)", re.M)
DATE = re.compile(r"\b\d{2}/\d{2}/\d{4}\b")
TICKER = re.compile(r"\b[A-Z]{4}\d{1,2}\b")
ABBREVIATIONS = ("S.A.", "p.p.", "Ltda.")  # a period inside a name or a unit, not a sentence end
SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-ZÀ-Ý\"“(])|\n+")
GREETING = re.compile(r"\b(?:Prezad[oa](?:\(a\))?|Car[oa](?:\(a\))?|Olá,?)\s+([A-ZÀ-Ý][a-zà-ÿ]+)")
# A promise of returns, in any wording. Until 19/12/2026 this was a list of fixed phrases
# ("retorno garantido", "sem risco"...), and "Os retornos são garantidos." or "sem nenhum
# risco de perda" passed. Five ways a text promises, matched on the text without accents,
# sentence by sentence:
RETURNS = r"(?:retorno|rendimento|rentabilidade|ganho|lucro|carteira|patrimonio|investimento|aplicacao|dinheiro)s?"
PROMISE_PATTERNS = [
    # 1. No risk, no loss.
    r"\b(?:sem|zero|livre de)\s+(?:nenhum\s+|qualquer\s+)?riscos?\b",
    r"\b(?:nenhum|risco)\s+(?:risco|zero|nenhum)\b",
    r"\bnao\s+(?:ha|existe|tem|havera|corre|correra)\s+(?:nenhum\s+|qualquer\s+)?riscos?\b",
    r"\bsem\s+(?:nenhuma\s+|qualquer\s+)?perdas?\b",
    # 2. Certainty.
    r"\b(?:com\s+(?:toda\s+(?:a\s+)?)?certeza|certamente|sem\s+duvida)\b",
    # 3. A return that is sure, safe or guaranteed ("retorno certo", "investimento seguro";
    #    "uma opção mais segura" compares and passes; "o investimento certo" is the right one;
    #    "nenhum investimento é seguro" denies).
    r"\b(?:retorno|rendimento|rentabilidade|ganho|lucro)s?\s+cert[oa]s?\b",
    rf"(?<!nenhum )(?<!nenhuma )\b{RETURNS}\s+(?:segur|garantid|assegurad)[oa]s?\b",
    rf"(?<!nenhum )(?<!nenhuma )\b{RETURNS}\b(?:\s+\S+){{0,3}}?"
    r"\s+(?<!nao )(?:e|sao|esta|estao|sera|serao)\s+(?:cert|segur)[oa]s?\b",
    rf"(?<!nao e )(?<!nao ha )(?<!sem )\bgarantia\s+de\s+{RETURNS}",
    # 4. A return that will rise, said as a fact ("o rendimento da carteira vai subir";
    #    "deve subir" is an expectation and passes, and so is a forecast for the Selic).
    rf"\b{RETURNS}\b(?:\s+\S+){{0,5}}?\s+(?:(?:vai|vao|ira|irao)\s+(?:se\s+)?"
    r"(?:render|subir|crescer|aumentar|valorizar|ganhar|lucrar|dobrar)|"
    r"(?:rendera|renderao|subira|subirao|crescera|crescerao|valorizara|valorizarao|aumentara|aumentarao))\b",
]
# 5. A guarantee, except the FGC's, which does guarantee bank deposits up to a limit
#    ("garantido pelo FGC"), and except a denial ("não está garantido", from the XP report's
#    notice). "Garantido" and "garantimos" promise by themselves; "garantir" or "garante" only
#    when a return follows: "para garantir que as ações estejam alinhadas ao seu objetivo" came
#    in 30 of the letters we measured and promises nothing. The noun "garantia" is left to
#    pattern 3, so the legal notice passes ("não é garantia de rentabilidade futura").
GUARANTEES = [
    r"(?<!nao e )(?<!nao esta )(?<!nao sao )(?<!nao estao )"
    r"\b(?:garantid[oa]s?|garantimos|garantiremos|assegurad[oa]s?|asseguramos)\b",
    r"\b(?:garant(?!ia)|assegur)\w*(?:\s+\S+){0,3}?\s+(?:retorno|rendimento|rentabilidade|ganho|lucro|valorizacao)s?\b",
]


def promises_in(text: str) -> list[str]:
    """The words of the text that promise a return, sentence by sentence (an empty list if none)."""
    found = []
    for sentence in sentences(text):
        lowered = plain(sentence)
        found += [m.group(0) for p in PROMISE_PATTERNS for m in re.finditer(p, lowered)]
        if "fgc" not in lowered:
            found += [m.group(0) for p in GUARANTEES for m in re.finditer(p, lowered)]
    return sorted(set(found))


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
LEFT_OUT_WORDS = [
    "de fora",
    "fora do calculo",
    "fora desse calculo",
    "fora deste calculo",
    "restante",
    "sem retorno",
    # "Não entram nesse cálculo os investimentos sem dado público" (Albert, 18/12/2026)
    "nao entra",
    "sem dado",
    "falta de dado",
    "sem rendimento",
]
# Where one clause ends and the next turns ("..., mas", "..., enquanto", ";"), on text without accents.
CLAUSE_BREAK = re.compile(r";|,?\s+\b(?:mas|enquanto|porem|contudo|embora|no entanto|ja)\b")
# Words that cheer, as whole words and not negated: "desfavorável" and "menos favorável" hold
# "favorável" but say the opposite (test client beatriz, 18/12/2026).
FAVOR = re.compile(
    r"(?<!menos )(?<!nao )\b(?:favorec|favoravel|benefici|impulsion|vantag|positivo para|bom para|ganhar com)"
)
CHART = re.compile(r"\bgrafico", re.I)  # on the text without accents
MARKUP = re.compile(r"\||\*\*|^#|^\s*[-*•]\s|\n", re.M)


def names(text: str, anchors: list[str]) -> bool:
    """Does the text name one of the anchors, as whole words? "Riza" is not in "desvalorizar".

    Until 18/12/2026 this was a plain substring test: a sentence on the real losing value
    ("o real deve se desvalorizar") counted as praise of Riza Lotus Plus.
    """
    lowered = plain(text)
    return any(re.search(rf"(?<!\w){re.escape(plain(a))}(?!\w)", lowered) for a in anchors)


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
    """Split a text into sentences (and lines), the unit in which a number must find its anchor.

    A period that closes an abbreviation ("S.A.", "p.p.") does not end the sentence: with
    the glossary, "CDB BANCO BTG PACTUAL S.A. (título emitido por um banco...)" was cut in
    two, and the explanation landed in another sentence.
    """
    found: list[str] = []
    for line in text.split("\n"):
        merged: list[str] = []
        for piece in SENTENCE_END.split(line):
            if merged and merged[-1].rstrip().endswith(ABBREVIATIONS):
                merged[-1] = f"{merged[-1]} {piece}"
            else:
                merged.append(piece)
        found += [s for s in merged if s.strip()]
    return found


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
                not_facts.append(f'{token} in "{sentence.strip()[:100]}"')
            elif not any(_is_year(v) for v in values) and [] not in matches:
                words = {w for anchor_list in matches for w in anchor_list}
                if not any(plain(w) in plain(sentence) for w in words):
                    unanchored.append(f'{token} in "{sentence.strip()[:120]}" (expected one of: {sorted(words)})')
    return [
        Check(
            "every number is in the fact sheet",
            not not_facts and not unknown_dates,
            "not in the facts (copy a facts[].value, never compute): "
            + ("; ".join(sorted(set(not_facts)) + unknown_dates) if not_facts or unknown_dates else "none"),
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
        # Clause by clause: "favorece exportadoras como WEGE3, enquanto para PETR4 o cenário
        # segue negativo" favors WEGE3, not PETR4 (test client beatriz, 18/12/2026).
        for clause in CLAUSE_BREAK.split(plain(sentence)):
            if FAVOR.search(clause):
                cheered += [f'{m["asset"]}: "{sentence.strip()[:120]}"' for m in reduced if names(clause, m["anchors"])]
    # "Multimercado" names the fund written nearest to it: an equity fund called multimarket
    # passed every other check (test client beatriz, Opportunity Capital). Nearest and not
    # any fund in the sentence: "Opportunity Capital caiu 4,13% e JGP Strategy, um fundo
    # multimercado" is right, and the whole-sentence rule failed it twice in a row.
    misclassed = []
    for sentence in sentences("\n".join(written_sections.values())):
        lowered = plain(sentence)
        for label in re.finditer(r"multimercado", lowered):
            fund = nearest_fund(lowered, label.start(), label.end(), ctx.funds)
            if fund and fund["asset_class"] != "multimarket":
                misclassed.append(f'{fund["asset"]}: "{sentence.strip()[:120]}"')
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
    loss_named = loss is None or (names(month, loss["anchors"]) and any(plain(size) in month for size in loss["sizes"]))
    return [
        Check(
            "the scenario does not favor an asset the plan suggests reducing",
            not cheered,
            "; ".join(cheered) or "none",
        ),
        Check(
            "the fund written next to multimercado is a multimarket fund",
            not misclassed,
            "; ".join(misclassed) or "none",
        ),
        Check(
            "the month speaks of what was left out only when the letter may name it",
            not left_out_talk,
            "; ".join(f'remove this sentence, the letter may name nothing left out: "{s}"' for s in left_out_talk)
            or "none",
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
    promises = promises_in(text)
    orders = sorted({m.group(0).strip(" .!?") for p in ORDER_PATTERNS for m in re.finditer(p, lowered, re.M)})
    sells = []
    for point in ctx.talk_points:
        for sentence in sentences(text):
            if names(sentence, point["anchors"]) and any(w in plain(sentence) for w in SELL_WORDS):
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
    missing_moves = [m["asset"] for m in ctx.moves if not names(written, m["anchors"])]
    missing_points = [p["asset"] for p in ctx.talk_points if not names(written, p["anchors"])]
    words = re.findall(r"[A-Za-zÀ-ÿ']+", written)
    english = english_words(written)
    return [
        Check("every suggested move is in the text", not missing_moves, f"missing: {missing_moves or 'none'}"),
        Check("every point to talk about is in the text", not missing_points, f"missing: {missing_points or 'none'}"),
        Check("written in Portuguese", not english, f"English words: {english or 'none'}"),
        Check(f"at most {MAX_WORDS} words", len(words) <= MAX_WORDS, f"{len(words)} words"),
    ]


def _term_pattern(form: str) -> re.Pattern:
    """A glossary form as a whole word, on plain text. Followed by "+", it is a rate
    ("IPCA + 7,47% ao ano") or part of a bond's name, not the term."""
    rate = "" if form.endswith("+") else r"(?!\s*\+)"
    return re.compile(rf"(?<![\w.]){re.escape(plain(form))}(?!\w){rate}")


def first_uses(text: str, glossary: list[dict]) -> dict[str, str]:
    """Each glossary term the text uses -> the sentence where it first appears.

    Longer forms are found first and blanked out, so "Tesouro IPCA+ 2029" is the
    bond and not a use of "IPCA". Words inside a quote are the research report's and
    are left out: asked to explain a term found in a quote, gpt-4.1 wrote the
    explanation inside the quote in 4 of 5 letters (test client beatriz), even after
    the correction, and a changed quote fails its own check. A term the letter
    writes in its own words is explained there.
    """
    patterns = term_patterns(glossary)
    first: dict[str, str] = {}
    for sentence in sentences(text):
        for term in terms_in(sentence, patterns):
            first.setdefault(term, sentence.strip())
    return first


def term_patterns(glossary: list[dict]) -> list[tuple[re.Pattern, str]]:
    """(pattern, term) for every form of every term, the longest forms first."""
    forms = sorted(((form, g["term"]) for g in glossary for form in g["forms"]), key=lambda f: -len(f[0]))
    return [(_term_pattern(form), term) for form, term in forms]


def terms_in(sentence: str, patterns: list[tuple[re.Pattern, str]]) -> list[str]:
    """The glossary terms a sentence uses, in the order of the patterns, quotes left out.

    Each match is blanked out before the shorter forms are tried, so the bond
    "Tesouro IPCA+" is not also a use of "IPCA".
    """
    lowered = plain(QUOTE.sub(lambda m: " " * len(m.group(0)), sentence))
    found = []
    for pattern, term in patterns:
        if pattern.search(lowered):
            found.append(term)
            lowered = pattern.sub(lambda m: " " * len(m.group(0)), lowered)
    return found


def misplaced_explanations(text: str, glossary: list[dict]) -> list[str]:
    """Each explanation in parentheses written in a sentence without its own term.

    Albert's letter on 18/12/2026 wrote "A inflação (a inflação oficial)": the IPCA's
    explanation (then "a inflação oficial") after a word that is not the IPCA. An explanation written again later
    is allowed: a check that asked for one only failed 8 of 10 letters on the first
    try, and gpt-4.1 kept explaining CDB and Tesouro IPCA+ again in the suggestions
    even after the correction. Explaining twice costs a few words, not clarity.
    """
    patterns = term_patterns(glossary)
    problems = []
    for g in glossary:
        opener = plain("(" + " ".join(g["explain"].split()))
        found = [s.strip() for s in sentences(text) if opener in plain(" ".join(s.split()))]
        problems += [
            f'{g["term"]}: "{s[:120]}" (this sentence does not say {g["term"]}: delete '
            f'"({g["explain"]})" from it, and never put it inside a quote)'
            for s in found
            if g["term"] not in terms_in(s, patterns)
        ]
    return problems


def nearest_fund(lowered: str, start: int, end: int, funds: list[dict]) -> dict | None:
    """The fund whose name is written nearest to lowered[start:end], or None if no fund is named."""
    distances = [
        (max(m.start() - end, start - m.end(), 0), fund)
        for fund in funds
        for anchor in fund["anchors"]
        for m in re.finditer(rf"\b{re.escape(plain(anchor))}\b", lowered)
    ]
    return min(distances, key=lambda d: d[0])[1] if distances else None


def glossary_checks(written: str, ctx: LetterContext) -> list[Check]:
    """The first time the LLM's text uses a glossary term, the same sentence has its explanation.

    The judge scored clarity 3 in every letter for an unexplained term, though the
    prompt asked to explain each one: an explanation written once in config is
    something code can check. The explanation may come before or after the term.
    """
    explain = {g["term"]: g["explain"] for g in ctx.glossary}
    first = first_uses(written, ctx.glossary)
    missing = [
        f'{term}: "{sentence[:120]}" (explain it in this sentence with "{explain[term]}")'
        for term, sentence in first.items()
        if plain(" ".join(explain[term].split())) not in plain(" ".join(sentence.split()))
    ]
    misplaced = misplaced_explanations(written, ctx.glossary)
    return [
        Check(
            "every market term is explained the first time, with the glossary's words",
            not missing,
            "; ".join(missing) or f"explained: {sorted(first) or 'no term used'}",
        ),
        Check(
            "each explanation sits with its own term",
            not misplaced,
            "; ".join(misplaced) or "none",
        ),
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
        + glossary_checks(written_text, ctx)
        + (style_checks(sections, ctx) + coherence_checks(sections, ctx) if sections else [])
    )
