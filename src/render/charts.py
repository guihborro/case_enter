"""The letter's three charts, drawn as SVG from the fact sheet.

Every label is a fact's value exactly as the letter writes it ("+3,02%"), and
every mark is drawn from that same value, so a chart cannot show a number the
letter's checks did not see. SVG keeps the labels as real text: sharp in print,
in the letter's font, and readable by the PDF checks.

Design (the dataviz rules this project follows):
  - month returns: emphasis, not categories. The client's bars in blue, the
    benchmarks in gray, each pair on its own rows; thin bars with a square base
    and a rounded end; the value at the tip, so no axis numbers are needed;
  - where the month's result came from: one bar per asset, in reais, from a
    zero line. Diverging: gains in blue to the right, losses in red to the
    left (the blue-red pair passed the palette validator), largest gain on top;
  - allocation: a dumbbell per asset class, today (light blue) to after the
    suggested moves (dark blue), over the profile's band (gray). Two shades of
    one hue, validated as an ordinal pair.
"""

from html import escape

from src.render.fonts import text_width

BLUE = "#257de0"  # the client's numbers
BLUE_LIGHT = "#84b9f3"  # allocation today
BLUE_DARK = "#1b64be"  # allocation after the moves
RED = "#ec4647"  # a loss: the other pole of the blue-red diverging pair
GRAY = "#a8a8a8"  # benchmarks: context, not the subject
BAND = "#e3e3e3"  # the profile's band: visible, but behind the data
CONNECTOR = "#c2c2c2"  # baseline and dumbbell line
INK = "#191919"
INK_SECONDARY = "#666666"
SURFACE = "#ffffff"

# Sizes in CSS pixels: each SVG is drawn at its real size, so 1 unit = 1 px.
RETURNS_WIDTH = 300  # beside a paragraph
ALLOCATION_WIDTH = 660  # the full text width of an A4 page with the letter's margins
FONT_SIZE = 10.5
FONT = f'font-size="{FONT_SIZE}"'  # the font family comes from the page (src/render/fonts.py)
ALLOCATION_LABEL_WIDTH = 150
TIP_GAP = 5  # between a bar's end and its value

# (row name, fact key) pairs: the client's number, then its benchmark.
RETURN_PAIRS = [
    (("Seus investimentos", "month_return"), ("CDI", "cdi")),
    (("Suas ações", "stocks_return"), ("Ibovespa", "ibovespa")),
]
ALLOCATION_ROWS = [
    ("fixed_income", "Renda fixa e crédito"),
    ("multimarket", "Multimercado"),
    ("equity", "Ações e fundos de ações"),
    ("cash", "Saldo em conta"),
]


def percent(text: str) -> float:
    """A fact's percentage as a number: '+3,02%' -> 3.02, '-16,38%' -> -16.38."""
    return float(text.strip().rstrip("%").replace(".", "").replace(",", "."))


def _room(labels: list[str], bold: bool = False) -> float:
    """Width of the widest label, plus a small margin: the room a column of labels needs."""
    return max(text_width(label, FONT_SIZE, bold) for label in labels) + 4


def _text(x: float, y: float, content: str, anchor: str = "start", color: str = INK, weight: str = "400") -> str:
    """One label, vertically centered on y."""
    return (
        f'<text x="{x:.1f}" y="{y:.1f}" {FONT} fill="{color}" font-weight="{weight}" '
        f'text-anchor="{anchor}" dominant-baseline="central">{escape(content)}</text>'
    )


def _bar(x_base: float, x_end: float, y: float, height: float, color: str, radius: float = 4) -> str:
    """A horizontal bar, square at its base and rounded at its data end (either direction)."""
    if abs(x_end - x_base) < 0.5:
        return ""
    r = min(radius, abs(x_end - x_base), height / 2)
    s = 1 if x_end > x_base else -1  # direction of growth
    path = (
        f"M{x_base:.1f},{y:.1f} H{x_end - s * r:.1f} Q{x_end:.1f},{y:.1f} {x_end:.1f},{y + r:.1f} "
        f"V{y + height - r:.1f} Q{x_end:.1f},{y + height:.1f} {x_end - s * r:.1f},{y + height:.1f} "
        f"H{x_base:.1f} Z"
    )
    return f'<path d="{path}" fill="{color}"/>'


def _svg(width: int, height: float, label: str, body: list[str]) -> str:
    """Wrap the marks in an SVG of the chart's size, with an accessible name."""
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height:.0f}" '
        f'viewBox="0 0 {width} {height:.0f}" role="img" aria-label="{escape(label)}">' + "".join(body) + "</svg>"
    )


def month_returns_chart(facts: dict[str, str]) -> str | None:
    """Bars of the month: the client's investments vs the CDI, the client's stocks vs the Ibovespa.

    A pair is drawn only if both of its facts exist; None if no pair does.
    """
    pairs = [pair for pair in RETURN_PAIRS if all(key in facts for _, key in pair)]
    if not pairs:
        return None
    values = [percent(facts[key]) for pair in pairs for _, key in pair]
    low, high = min(0.0, *values), max(0.0, *values)
    names = _room([name for pair in pairs for name, _ in pair]) + 8
    room = TIP_GAP + _room([facts[key] for pair in pairs for _, key in pair], bold=True)
    left = names + (room if low < 0 else 0)
    right = RETURNS_WIDTH - (room if high > 0 else 0)

    def x(value: float) -> float:
        """The horizontal position of a value on this chart's scale."""
        return left + (value - low) / (high - low) * (right - left)

    row, bar, gap = 19, 11, 9
    body, y = [], 2
    for pair in pairs:
        for (name, key), color in zip(pair, (BLUE, GRAY), strict=True):
            value = percent(facts[key])
            center = y + row / 2
            body.append(_text(0, center, name, color=INK if color == BLUE else INK_SECONDARY))
            body.append(_bar(x(0), x(value), center - bar / 2, bar, color))
            tip = x(value) + (TIP_GAP if value >= 0 else -TIP_GAP)
            body.append(_text(tip, center, facts[key], "start" if value >= 0 else "end", weight="600"))
            y += row
        y += gap
    height = y - gap + 2
    body.insert(
        0, f'<line x1="{x(0):.1f}" y1="0" x2="{x(0):.1f}" y2="{height:.0f}" stroke="{CONNECTOR}" stroke-width="1"/>'
    )
    label = "; ".join(f"{name} {facts[key]}" for pair in pairs for name, key in pair)
    return _svg(RETURNS_WIDTH, height, f"Rendimento no mês: {label}", body)


def money(text: str) -> float:
    """A fact's amount in reais as a number: 'R$ 2.660,84' -> 2660.84, '-R$ 3.023,04' -> -3023.04."""
    sign = -1 if text.strip().startswith("-") else 1
    return sign * float(text.replace("R$", "").strip(" -").replace(".", "").replace(",", "."))


def contribution_chart(rows: list[tuple[str, str]]) -> str | None:
    """Where the month's result came from: each asset's gain or loss in reais, largest gain on top.

    Args:
        rows: (asset name, fact value in reais) for each asset with a month result.

    Returns:
        The SVG, or None when fewer than two assets have a result (nothing to compare).
    """
    if len(rows) < 2:
        return None
    rows = sorted(rows, key=lambda r: money(r[1]), reverse=True)
    values = [money(value) for _, value in rows]
    low, high = min(0.0, *values), max(0.0, *values)
    names = _room([name for name, _ in rows]) + 8
    room = TIP_GAP + _room([value for _, value in rows], bold=True)
    left = names + (room if low < 0 else 0)
    right = ALLOCATION_WIDTH - (room if high > 0 else 0)

    def x(value: float) -> float:
        """The horizontal position of a value on this chart's scale."""
        return left + (value - low) / (high - low) * (right - left)

    row, bar = 17, 10
    body, y = [], 2
    for (name, value_text), value in zip(rows, values, strict=True):
        center = y + row / 2
        body.append(_text(0, center, name))
        body.append(_bar(x(0), x(value), center - bar / 2, bar, BLUE if value >= 0 else RED))
        tip = x(value) + (TIP_GAP if value >= 0 else -TIP_GAP)
        body.append(_text(tip, center, value_text, "start" if value >= 0 else "end", weight="600"))
        y += row
    height = y + 2
    body.insert(
        0, f'<line x1="{x(0):.1f}" y1="0" x2="{x(0):.1f}" y2="{height:.0f}" stroke="{CONNECTOR}" stroke-width="1"/>'
    )
    label = "; ".join(f"{name} {value}" for name, value in rows)
    return _svg(ALLOCATION_WIDTH, height, f"Ganho ou perda de cada investimento no mês: {label}", body)


def _dot(x: float, y: float, color: str) -> str:
    """A marker with a ring in the surface color, so overlapping dots stay readable."""
    return f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4.5" fill="{color}" stroke="{SURFACE}" stroke-width="2"/>'


def _legend(y: float) -> list[str]:
    """Today, after the moves, and the profile's band, in one row."""
    items, x = [], 0.0
    for kind, color, name in (
        ("dot", BLUE_LIGHT, "Hoje"),
        ("dot", BLUE_DARK, "Após os ajustes"),
        ("band", BAND, "Faixa do seu perfil"),
    ):
        if kind == "dot":
            items.append(_dot(x + 5, y, color))
        else:
            items.append(f'<rect x="{x:.1f}" y="{y - 5:.1f}" width="14" height="10" rx="2" fill="{color}"/>')
        items.append(_text(x + 18, y, name, color=INK_SECONDARY))
        x += 18 + text_width(name, FONT_SIZE) + 16
    return items


def allocation_chart(facts: dict[str, str], allocation_after: dict) -> str | None:
    """Each asset class today and after the suggested moves, over its band in the profile.

    Args:
        facts: the fact sheet; class_<name> is today's share, after_<name> the share after the moves.
        allocation_after: recommendations.json's allocation_after, for each class's band (drawn, not labeled).

    Returns:
        The SVG, or None when there is no plan (no after_* facts).
    """
    rows = [(n, name) for n, name in ALLOCATION_ROWS if f"class_{n}" in facts and f"after_{n}" in facts]
    if not rows:
        return None
    highest = max(
        max(percent(facts[f"class_{n}"]), percent(facts[f"after_{n}"]), allocation_after[n]["band_pct"][1])
        for n, _ in rows
    )
    # Room for the row names, and for a value label outside each end of the dumbbells.
    values = [facts[f"{kind}_{n}"] for n, _ in rows for kind in ("class", "after")]
    room = 9 + _room(values, bold=True)
    left, right = max(ALLOCATION_LABEL_WIDTH, _room([name for _, name in rows]) + 8) + room, ALLOCATION_WIDTH - room

    def x(value: float) -> float:
        """The horizontal position of a value on this chart's scale."""
        return left + value / highest * (right - left)

    # An arrowhead shows the direction of each change, from today to after the moves.
    body = [
        '<defs><marker id="arrow" viewBox="0 0 6 6" refX="5" refY="3" markerWidth="3.5" markerHeight="3.5" '
        f'orient="auto"><path d="M0,0 L6,3 L0,6 Z" fill="{CONNECTOR}"/></marker></defs>',
        *_legend(7),
    ]
    row, band, y = 24, 14, 22
    for n, name in rows:
        center = y + row / 2
        low, high = allocation_after[n]["band_pct"]
        before, after = percent(facts[f"class_{n}"]), percent(facts[f"after_{n}"])
        body.append(_text(0, center, name))
        body.append(
            f'<rect x="{x(low):.1f}" y="{center - band / 2:.1f}" width="{x(high) - x(low):.1f}" '
            f'height="{band}" rx="3" fill="{BAND}"/>'
        )
        if abs(x(after) - x(before)) < 1:  # no change: one dot, one label
            body += [_dot(x(after), center, BLUE_DARK), _text(x(after) + 9, center, facts[f"after_{n}"], weight="600")]
        else:
            # The arrow ends just before the dot; on a short change it would cover the line, so none.
            long = abs(x(after) - x(before)) > 28
            stop = x(after) - (8 if after > before else -8) if long else x(after)
            arrow = ' marker-end="url(#arrow)"' if long else ""
            body.append(
                f'<line x1="{x(before):.1f}" y1="{center:.1f}" x2="{stop:.1f}" y2="{center:.1f}" '
                f'stroke="{CONNECTOR}" stroke-width="2"{arrow}/>'
            )
            body += [_dot(x(before), center, BLUE_LIGHT), _dot(x(after), center, BLUE_DARK)]
            # Each value outside its own end of the dumbbell, so the two never collide.
            lower, upper = sorted([(before, f"class_{n}", "400"), (after, f"after_{n}", "600")])
            body.append(_text(x(lower[0]) - 9, center, facts[lower[1]], "end", weight=lower[2]))
            body.append(_text(x(upper[0]) + 9, center, facts[upper[1]], weight=upper[2]))
        y += row
    label = "; ".join(f"{name}: hoje {facts[f'class_{n}']}, após os ajustes {facts[f'after_{n}']}" for n, name in rows)
    return _svg(ALLOCATION_WIDTH, y + 2, f"Alocação do patrimônio: {label}", body)
