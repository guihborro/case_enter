"""Step 6, part 1: what the letter may say, prepared by code.

Every number the letter may use is a fact here, already written the Brazilian
way ("R$ 74.672,62", "+3,02%"), with a label saying what it measures and the
words that name it in a sentence (anchors). The LLM copies; letter_checks.py
checks that every number in the letter is a fact and sits in a sentence with
one of its anchors, so a right number cannot be given to the wrong thing.

Each fact also says where it comes from (source): the statement, a public
series and its window, the plan, or a calculation of code on those. The LLM
does not see it; letter.json keeps it for the advisor.

The LLM sees no name, no account and no statement: code adds the greeting and
the signature. It does not see the matured bond either: the advisor must
confirm where that money is before a letter mentions it.
"""

from dataclasses import asdict, dataclass, field
from datetime import date

from src import format_br as br
from src.letter.names import anchors_for, bond_rate, short_name
from src.research.macro_schema import MacroView

PORTFOLIO = ["carteira", "investimentos", "aplicações", "patrimônio", "investido", "ativos"]
CASH = ["saldo", "caixa", "conta", "parado"]
CLASSES = {
    "fixed_income": ("renda fixa e crédito", ["renda fixa", "crédito"]),
    "multimarket": ("multimercado", ["multimercado"]),
    "equity": ("ações e fundos de ações", ["ações", "renda variável", "bolsa"]),
    "cash": ("saldo em conta", CASH),
}
THEMES = {
    "selic": ["selic", "juros"],
    "inflation": ["ipca", "inflação"],
    "activity": ["pib", "economia", "atividade", "cresc"],
    "brl": ["dólar", "câmbio", "real"],
    "commodity_prices": ["commodit"],
    "fiscal_risk": ["fiscal", "dívida", "eleiç", "gasto"],
}
MONTHS = [
    "janeiro",
    "fevereiro",
    "março",
    "abril",
    "maio",
    "junho",
    "julho",
    "agosto",
    "setembro",
    "outubro",
    "novembro",
    "dezembro",
]
# Why a holding is on the list to talk about, in the client's words. R1 says which
# part of the rule failed: "not consolidated" is wrong for a stock listed for 18 years.
REASONS_PT = {
    "large_monthly_drop": "caiu {drop} no mês",
    "R1_years": "está na bolsa há menos tempo do que o perfil pede para considerar uma empresa consolidada",
    "R1_dividends": "não pagou dividendos com a regularidade que o perfil pede para ações",
    "unconfirmed_R1": "não foi possível confirmar a regra do perfil para ações",
    "not_allowed_R2": "não tem a classificação de crédito que o perfil pede",
    "unconfirmed_R2": "a classificação de crédito que o perfil pede não está confirmada",
}


@dataclass
class Fact:
    """One number (or date, or quote) the letter may use, written exactly as the letter must write it.

    Attributes:
        key: stable id, e.g. "cash_share" or "move_C3".
        label: what it measures, in Portuguese (the LLM reads it).
        value: the text to copy, e.g. "19,3%".
        anchors: words that name it; one must be in the sentence that uses it ([] for dates).
        source: where the number comes from, in Portuguese, for the advisor (never sent to the LLM).
    """

    key: str
    label: str
    value: str
    anchors: list[str]
    source: str = ""


@dataclass
class LetterContext:
    """Everything the checks need to judge a letter: the facts and what must, or must not, be said."""

    client_first_name: str
    advisor_name: str
    facts: list[Fact]
    moves: list[dict] = field(default_factory=list)  # {"asset", "anchors", "action"}: must be in the text
    talk_points: list[dict] = field(default_factory=list)  # {"asset", "anchors"}: never suggest selling
    hidden: list[dict] = field(default_factory=list)  # {"asset", "anchors"}: must not be mentioned
    largest_loss: dict | None = None  # {"asset", "anchors", "sizes"}: the month paragraph must name it and its size
    # {"asset", "anchors", "asset_class"}: a fund's class is never guessed
    funds: list[dict] = field(default_factory=list)
    # names the letter may give as left out of the month (a hidden asset is never one)
    left_out: list[str] = field(default_factory=list)
    # assets whose profile limit is still broken after this month's plan (recommendations.json)
    continues: list[str] = field(default_factory=list)
    known_tickers: set[str] = field(default_factory=set)
    legal_notice: str = ""
    # {"term", "forms", "explain"} (config/letter.yaml): explained the first time the letter uses it
    glossary: list[dict] = field(default_factory=list)

    def as_dict(self) -> dict:
        """The context as plain JSON-ready data."""
        data = asdict(self)
        data["known_tickers"] = sorted(self.known_tickers)
        return data


# ---------- the fact sheet, one group at a time (the order is the order the LLM reads) ----------

STATEMENT = "Extrato da conta, lido pelo LLM e conferido pelo código (somas e cada valor escrito no extrato)"
ON_STATEMENT = "Cálculo do código sobre o extrato"
PLAN = "Plano de sugestões (passo 5)"


def _window(metrics: dict) -> str:
    """The month analyzed, as the sources write it: '07/04/2025 a 07/05/2025'."""
    start, end = (date.fromisoformat(metrics["window"][k]) for k in ("start", "end"))
    return f"{br.day(start)} a {br.day(end)}"


def _return_source(position: dict, window: str) -> str:
    """Where one asset's month return comes from: the stock's B3 close or the fund's CVM quota or report."""
    if position["kind"] == "stock":
        return f"B3, fechamento diário da ação (Yahoo Finance), {window}"
    if position.get("fidc_report"):
        start, end = (br.day(date.fromisoformat(position["fidc_report"][k])) for k in ("start", "end"))
        return (
            f"CVM, informe mensal do FIDC (CNPJ {position['cnpj']}): rendimento de {start} a {end}, "
            f"no lugar de {window} (o FIDC não publica cota diária; decisão de 18/12/2026)"
        )
    return f"CVM, cota diária do fundo (CNPJ {position['cnpj']}), {window}"


def _date_facts(metrics: dict) -> list[Fact]:
    """The letter's date, the start of the month analyzed, and the days of a FIDC's monthly report."""
    reference, start = date.fromisoformat(metrics["reference_date"]), date.fromisoformat(metrics["window"]["start"])
    fidc = [
        Fact(
            f"fidc_{edge}_{p['name']}",
            f"{short_name(p['name'])}: {'início' if edge == 'start' else 'fim'} do período do informe mensal da CVM",
            br.day(date.fromisoformat(p["fidc_report"][edge])),
            [],
            "CVM, informe mensal do FIDC (o fundo não publica cota diária)",
        )
        for p in metrics["positions"]
        if p.get("fidc_report")
        for edge in ("start", "end")
    ]
    return [
        Fact("reference_date", "Data da carta", br.day(reference), [], "Pedido da carta (data de referência)"),
        Fact(
            "month_start",
            "Início do mês analisado (o mês vai até a data da carta)",
            br.day(start),
            [],
            "Código: um mês antes da data da carta (hipótese: o case não diz qual mês)",
        ),
    ] + fidc


def _total_facts(metrics: dict) -> list[Fact]:
    """Equity, idle cash and what the cash missed earning.

    The total invested in reais is left out: the letter gives the share of it the month
    covers, and a figure it does not need can only be given to the wrong thing (a letter
    called R$ 312.186,20, the total invested, "63,8% of it" and passed every check).
    """
    totals, cash = metrics["totals"], metrics["cash"]
    return [
        Fact("equity", "Patrimônio total", br.brl(totals["equity"]), ["patrimônio"], STATEMENT),
        Fact("cash", "Saldo parado em conta", br.brl(totals["cash"]), CASH, STATEMENT),
        Fact(
            "cash_share",
            "Saldo em conta, em % do patrimônio",
            br.pct(cash["share_of_equity_pct"], 1),
            CASH,
            f"{ON_STATEMENT}: saldo ÷ patrimônio",
        ),
        Fact(
            "cash_missed",
            "Quanto o saldo parado teria rendido no mês se estivesse aplicado rendendo o mesmo que o CDI",
            br.brl(cash["cdi_income_missed"]),
            CASH + ["cdi", "rend"],
            f"Cálculo do código: saldo × CDI de {_window(metrics)} (Banco Central, série SGS 12), antes de impostos",
        ),
    ]


def _month_facts(metrics: dict) -> list[Fact]:
    """The month's return and gain: all assets with public data, stocks, funds."""
    month = metrics["month"]
    all_data = month["all_with_data"]
    window = _window(metrics)
    both = f"Cálculo do código, {window}: ações pelo fechamento diário da B3, fundos pela cota diária da CVM"
    stocks = f"Cálculo do código, {window}: fechamento diário de cada ação na B3 (Yahoo Finance)"
    funds = f"Cálculo do código, {window}: cota diária de cada fundo na CVM"
    return [
        Fact(
            "month_return",
            "Rendimento no mês dos investimentos com dado público",
            br.pct(all_data["return_pct"], 2, signed=True),
            PORTFOLIO,
            both,
        ),
        Fact(
            "month_pnl",
            "Resultado no mês dos investimentos com dado público (negativo é perda)",
            br.brl(all_data["pnl"]),
            PORTFOLIO + ["ganho", "result"],
            both,
        ),
        Fact(
            "month_coverage",
            "Parte do total investido com rendimento do mês calculado",
            br.pct(all_data["share_of_invested_pct"], 1),
            ["investido"],  # not "patrimônio": equity includes the cash (two letters called it "do patrimônio")
            f"{ON_STATEMENT}: valor dos ativos com rendimento do mês ÷ total investido",
        ),
        Fact(
            "stocks_return",
            "Rendimento no mês das ações (só as ações: os fundos de ações estão nos fundos)",
            br.pct(month["stocks"]["return_pct"], 2, signed=True),
            ["ações"],
            stocks,
        ),
        Fact(
            "stocks_pnl",
            "Resultado no mês das ações, sem os fundos de ações (negativo é perda)",
            br.brl(month["stocks"]["pnl"]),
            ["ações"],
            stocks,
        ),
        Fact(
            "funds_return",
            "Rendimento no mês de todos os fundos juntos, de todas as classes (não só multimercado)",
            br.pct(month["funds"]["return_pct"], 2, signed=True),
            ["fundos"],
            funds,
        ),
        Fact(
            "funds_pnl",
            "Resultado no mês de todos os fundos juntos, de todas as classes (negativo é perda)",
            br.brl(month["funds"]["pnl"]),
            ["fundos"],
            funds,
        ),
    ]


def _benchmark_facts(metrics: dict) -> list[Fact]:
    """CDI and Ibovespa for the same window; the IPCA is the latest published, from another month."""
    bench, comparisons = metrics["benchmarks"], metrics["comparisons"]
    ipca = bench["ipca"]
    ipca_month = f"{MONTHS[int(ipca['month'][5:7]) - 1]} de {ipca['month'][:4]}"
    above = comparisons["all_with_data_minus_cdi_pp"]
    stocks_gap = comparisons["stocks_minus_ibovespa_pp"]
    window = _window(metrics)
    ipca_source = "Banco Central, séries SGS 433 e 13522 (IBGE): o último IPCA já publicado na data da carta"
    return [
        Fact(
            "cdi",
            "CDI no mesmo período",
            br.pct(bench["cdi"]["return_pct"], 2),
            ["cdi"],
            f"Banco Central, série SGS 12 (CDI diário), {window}",
        ),
        Fact(
            "ibovespa",
            "Ibovespa no mesmo período",
            br.pct(bench["ibovespa"]["return_pct"], 2, signed=True),
            ["ibovespa"],
            f"Yahoo Finance (^BVSP, fechamento diário), {window}",
        ),
        Fact(
            "ipca_month",
            f"IPCA de {ipca_month}, o último publicado na data da carta (é de outro mês: "
            "não comparar com o rendimento do mês)",
            br.pct(ipca["month_pct"], 2),
            ["ipca", "inflação"],
            ipca_source,
        ),
        Fact(
            "ipca_12m",
            f"IPCA em 12 meses até {ipca_month}",
            br.pct(ipca["twelve_months_pct"], 2),
            ["ipca", "inflação"],
            ipca_source,
        ),
        Fact(
            "month_vs_cdi",
            f"Rendimento dos investimentos com dado público {'acima' if above >= 0 else 'abaixo'} do CDI",
            f"{br.number(abs(above), 2)} pontos percentuais",
            ["cdi"],
            "Cálculo do código: rendimento dos investimentos com dado público menos o CDI",
        ),
        Fact(
            "stocks_vs_ibovespa",
            f"Ações {'acima' if stocks_gap >= 0 else 'abaixo'} do Ibovespa",
            f"{br.number(abs(stocks_gap), 2)} pontos percentuais",
            ["ibovespa"],
            "Cálculo do código: rendimento das ações menos o Ibovespa",
        ),
    ]


def _allocation_facts(metrics: dict) -> list[Fact]:
    """Each asset class and private credit, in % of equity."""
    facts = []
    for row in metrics["allocation"]:
        label, anchors = CLASSES[row["asset_class"]]
        facts.append(
            Fact(
                f"class_{row['asset_class']}",
                f"{label.capitalize()}, em % do patrimônio",
                br.pct(row["share_of_equity_pct"], 1),
                anchors,
                f"{ON_STATEMENT}: valor da classe ÷ patrimônio (classes em config/asset_master.csv)",
            )
        )
    facts.append(
        Fact(
            "private_credit_share",
            "Fundos de crédito privado, em % do patrimônio",
            br.pct(metrics["concentration"]["private_credit_share_of_equity_pct"], 1),
            ["crédito privado"],
            f"{ON_STATEMENT}: fundos de crédito privado (config/asset_master.csv) ÷ patrimônio",
        )
    )
    return facts


def _position_facts(metrics: dict, master: dict) -> list[Fact]:
    """The month return of each asset that has one."""
    window = _window(metrics)
    return [
        Fact(
            f"return_{p['name']}",
            f"{short_name(p['name'])}: rendimento no mês",
            br.pct(p["month_return_pct"], 2, signed=True),
            anchors_for(p["name"], master.get(p["name"])),
            _return_source(p, window),
        )
        for p in metrics["positions"]
        if p.get("month_return_pct") is not None
    ]


def _contribution_facts(metrics: dict, master: dict) -> list[Fact]:
    """Where the month's result came from: each asset's gain or loss in reais, and the largest share of the
    month's gain (or, in a month with a loss, of the loss)."""
    with_pnl = [p for p in metrics["positions"] if p.get("month_pnl") is not None]
    facts = [
        Fact(
            f"pnl_{p['name']}",
            f"{short_name(p['name'])}: {'ganho' if p['month_pnl'] >= 0 else 'perda'} no mês, em reais",
            br.brl(p["month_pnl"]),
            anchors_for(p["name"], master.get(p["name"])),
            "Cálculo do código: valor no início do mês × rendimento do mês (mesma fonte do rendimento)",
        )
        for p in sorted(with_pnl, key=lambda p: p["month_pnl"], reverse=True)
    ]
    shares = [p for p in with_pnl if p.get("contribution_pct") is not None]
    if shares:
        top = max(shares, key=lambda p: p["contribution_pct"])
        gain = metrics["month"]["all_with_data"]["pnl"] > 0
        part, result = ("do ganho", "ganho") if gain else ("da perda", "perda")
        facts.append(
            Fact(
                f"contribution_{top['name']}",
                f"{short_name(top['name'])}: parte {part} do mês dos investimentos com dado público",
                br.pct(top["contribution_pct"], 1),
                anchors_for(top["name"], master.get(top["name"])),
                f"Cálculo do código: {result} do ativo ÷ {result} dos investimentos com dado público",
            )
        )
    return facts


def _plan_facts(plan: dict, master: dict) -> list[Fact]:
    """Each suggested amount (computed by code), the totals and the allocation after the plan."""
    facts = []
    for m in plan["moves"]:
        name, anchors = short_name(m["asset"]), anchors_for(m["asset"], master.get(m["asset"]))
        verb = "Reduzir" if m["action"] == "reduce" else "Aplicar em"
        how = (
            "valor escolhido pelo LLM dentro do limite que o código calcula"
            if m["action"] == "reduce"
            else "parte escolhida pelo LLM × orçamento do mês calculado pelo código"
        )
        facts.append(
            Fact(
                f"move_{m['candidate_id']}",
                f"{verb} {name}: valor sugerido",
                br.brl(m["amount_brl"]),
                anchors,
                f"{PLAN}: {how}",
            )
        )
        if m["share_pct"]:
            facts.append(
                Fact(
                    f"share_{m['candidate_id']}",
                    f"{name}: parte das aplicações sugeridas",
                    f"{m['share_pct']}%",
                    anchors,
                    f"{PLAN}: parte escolhida pelo LLM entre os candidatos do perfil",
                )
            )
        if m.get("product"):  # a specific government bond: its rate on the letter's date and its maturity
            product = m["product"]
            rate_day = br.day(date.fromisoformat(product["rate_date"]))
            facts += [
                Fact(
                    f"rate_{m['candidate_id']}",
                    f"{name}: taxa de compra no Tesouro Direto em {rate_day}",
                    bond_rate(product),
                    anchors + ["taxa"],
                    f"Tesouro Transparente: taxas de compra do Tesouro Direto em {rate_day}",
                ),
                Fact(
                    f"maturity_{m['candidate_id']}",
                    f"{name}: data de vencimento",
                    br.day(date.fromisoformat(product["maturity"])),
                    [],
                    "Tesouro Transparente: títulos à venda no Tesouro Direto",
                ),
            ]
    totals = plan["totals"]
    if totals["purchases_brl"]:
        facts.append(
            Fact(
                "purchases_total",
                "Total das aplicações sugeridas",
                br.brl(totals["purchases_brl"]),
                ["aplica", "compra", "invest", "direcion", "aloc"],
                f"{PLAN}: soma das aplicações, calculada pelo código",
            )
        )
    if totals["reductions_brl"]:
        facts.append(
            Fact(
                "reductions_total",
                "Total das reduções sugeridas",
                br.brl(totals["reductions_brl"]),
                ["redu", "resgat", "retir"],
                f"{PLAN}: soma das reduções, calculada pelo código",
            )
        )
    for name, row in plan["allocation_after"].items():
        label, anchors = CLASSES[name]
        facts.append(
            Fact(
                f"after_{name}",
                f"{label.capitalize()} depois dos ajustes sugeridos, em % do patrimônio",
                br.pct(row["after_pct"], 1),
                anchors,
                f"{PLAN}: carteira do extrato depois das sugestões, calculada pelo código",
            )
        )
    return facts


def _scenario_facts(macro: MacroView | None) -> list[Fact]:
    """The report's date and, per theme, its quote: the projections may be cited as the report writes them."""
    if macro is None:
        return []
    report = f"Relatório Macro Mensal da XP de {br.day(date.fromisoformat(macro.report_date))}"
    return [
        Fact(
            "report_date",
            "Data do relatório Macro Mensal da XP usado no cenário",
            br.day(date.fromisoformat(macro.report_date)),
            [],
            f"{report}: o último publicado até a data da carta",
        )
    ] + [
        Fact(
            f"scenario_{t.theme}",
            f"{t.theme}: {t.direction}. {t.summary}",
            t.evidence,
            THEMES[t.theme],
            f"{report}: citação literal, conferida pelo código (passo 3)",
        )
        for t in macro.themes
    ]


def build_facts(metrics: dict, plan: dict, macro: MacroView | None, master: dict) -> list[Fact]:
    """Every number the letter may use: from metrics.json, recommendations.json and the macro view."""
    return (
        _date_facts(metrics)
        + _total_facts(metrics)
        + _month_facts(metrics)
        + _benchmark_facts(metrics)
        + _allocation_facts(metrics)
        + _position_facts(metrics, master)
        + _contribution_facts(metrics, master)
        + _plan_facts(plan, master)
        + _scenario_facts(macro)
    )


# ---------- what must, or must not, be said ----------


def _reason_codes(reason: str, suitability: dict, stock_rules: dict) -> list[str]:
    """Split 'not_allowed_R1' into the part of R1 that failed: years listed, dividends, or both."""
    if reason != "not_allowed_R1":
        return [reason]
    codes = []
    if suitability.get("years_listed", 0) < stock_rules["min_years_listed"]:
        codes.append("R1_years")
    if len(suitability.get("dividend_years", [])) < stock_rules["dividend_years_required"]:
        codes.append("R1_dividends")
    return codes


def talk_points(candidates: dict, metrics: dict, profile: dict) -> list[dict]:
    """Holdings to talk about with the client (a large drop, outside the profile): never a sale."""
    returns = {p["name"]: p.get("month_return_pct") for p in metrics["positions"]}
    lenses = {h["asset"]: h["lenses"] for h in candidates["holdings"]}
    points = []
    for review in candidates["reviews"]:
        if review["action"] != "review":
            continue
        drop = br.pct(abs(returns.get(review["asset"]) or 0), 2)
        suitability = lenses.get(review["asset"], {}).get("suitability", {})
        codes = [c for r in review["reasons"] for c in _reason_codes(r, suitability, profile["stocks"])]
        points.append(
            {
                "asset": short_name(review["asset"]),
                "why": [REASONS_PT.get(c, "precisa de uma revisão").format(drop=drop) for c in codes],
            }
        )
    return points


def hidden_assets(candidates: dict, master: dict) -> list[dict]:
    """Assets the letter must not mention yet: a matured bond the advisor must confirm first."""
    return [
        {"asset": r["asset"], "anchors": anchors_for(r["asset"], master.get(r["asset"]))}
        for r in candidates["reviews"]
        if r["action"] == "confirm_matured"
    ]


def largest_loss(metrics: dict, master: dict) -> dict | None:
    """The asset that lost the most in reais this month (None if none lost): the letter must not hide it,
    nor play it down. Its sizes are written without a sign, as after a word like "perda" or "caiu"."""
    losses = [p for p in metrics["positions"] if (p.get("month_pnl") or 0) < 0]
    if not losses:
        return None
    worst = min(losses, key=lambda p: p["month_pnl"])
    return {
        "asset": short_name(worst["name"]),
        "anchors": anchors_for(worst["name"], master.get(worst["name"])),
        "sizes": [br.brl(abs(worst["month_pnl"])), br.pct(abs(worst["month_return_pct"]), 2)],
    }


def build_context(
    portfolio: dict,
    metrics: dict,
    candidates: dict,
    plan: dict,
    macro: MacroView | None,
    master: dict,
    universe: list[dict],
    legal_notice: str = "",
    glossary: list[dict] | None = None,
) -> LetterContext:
    """Everything the letter step needs from the earlier steps, for the brief and for the checks."""
    statement = portfolio["statement"]
    stocks = [p["name"] for p in metrics["positions"] if p["kind"] == "stock"]
    tickers = set(stocks) | {master[s]["current_ticker"] for s in stocks if master.get(s, {}).get("current_ticker")}
    tickers |= {u["name"] for u in universe if u["kind"] == "stock"}
    reviewed = {r["asset"] for r in candidates["reviews"] if r["action"] == "review"}
    hidden = hidden_assets(candidates, master)
    hidden_names = {h["asset"] for h in hidden}
    reducing = {m["asset"] for m in plan["moves"] if m["action"] == "reduce"}
    return LetterContext(
        client_first_name=statement["client_name"].split()[0],
        advisor_name=statement["advisor_name"],
        facts=build_facts(metrics, plan, macro, master),
        moves=[
            {
                "asset": short_name(m["asset"]),
                "anchors": anchors_for(m["asset"], master.get(m["asset"])),
                "action": m["action"],
            }
            for m in plan["moves"]
        ],
        talk_points=[{"asset": short_name(a), "anchors": anchors_for(a, master.get(a))} for a in sorted(reviewed)],
        hidden=hidden,
        largest_loss=largest_loss(metrics, master),
        left_out=[
            short_name(x["name"])
            for x in metrics["month"]["all_with_data"]["without_return"]
            if x["name"] not in hidden_names
        ],
        continues=sorted(
            {short_name(a) for row in plan.get("limits_after_plan", []) for a in row["assets"] if a in reducing}
        ),
        funds=[
            {"asset": short_name(p["name"]), "anchors": anchors_for(p["name"]), "asset_class": p["asset_class"]}
            for p in metrics["positions"]
            if p["kind"] == "fund"
        ],
        known_tickers=tickers,
        legal_notice=legal_notice,
        glossary=glossary or [],
    )
