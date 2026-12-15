"""Step 6, part 1: what the letter may say, prepared by code.

Every number the letter may use is a fact here, already written the Brazilian
way ("R$ 74.672,62", "+3,02%"), with a label saying what it measures and the
words that name it in a sentence (anchors). The LLM copies; letter_checks.py
checks that every number in the letter is a fact and sits in a sentence with
one of its anchors, so a right number cannot be given to the wrong thing.

The LLM sees no name, no account and no statement: code adds the greeting and
the signature. It does not see the matured bond either: the advisor must
confirm where that money is before a letter mentions it.
"""

import unicodedata
from dataclasses import asdict, dataclass, field
from datetime import date

from src import format_br as br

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
MONTHS = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro",
          "outubro", "novembro", "dezembro"]
FUND_WORDS = {"ADVISORY", "FIC", "FIM", "FIA", "FIRF", "FI", "-"}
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
    key: str
    label: str          # what it measures, in Portuguese
    value: str          # exactly as the letter must write it
    anchors: list[str]  # at least one must be in the sentence that uses it; [] = dates


@dataclass
class LetterContext:
    """Everything the checks need besides the facts."""
    client_first_name: str
    advisor_name: str
    facts: list[Fact]
    moves: list[dict] = field(default_factory=list)        # {"asset", "anchors"}
    talk_points: list[dict] = field(default_factory=list)  # {"asset", "anchors"}: never suggest selling
    hidden: list[dict] = field(default_factory=list)       # {"asset", "anchors"}: must not be mentioned
    known_tickers: set[str] = field(default_factory=set)
    legal_notice: str = ""

    def as_dict(self) -> dict:
        data = asdict(self)
        data["known_tickers"] = sorted(self.known_tickers)
        return data


def plain(text: str) -> str:
    """Lower case without accents, so 'Ibiúna' and 'ibiuna' match."""
    return "".join(c for c in unicodedata.normalize("NFD", text.casefold()) if unicodedata.category(c) != "Mn")


def short_name(name: str) -> str:
    """'Riza Lotus Plus Advisory FIC FIRF REF DI CP' -> 'Riza Lotus Plus'; tickers stay."""
    words = []
    for word in name.split():
        if word.upper() in FUND_WORDS:
            break
        words.append(word)
    return " ".join(words) or name


def anchors_for(name: str, master_row: dict | None = None) -> list[str]:
    """Words that name an asset in a sentence."""
    if master_row and master_row.get("kind") == "stock":
        current = master_row.get("current_ticker")
        return [name] + ([current] if current and current != name else [])
    short = short_name(name)
    if short.startswith("Tesouro"):
        return [short]
    if short.upper().startswith("CDB"):  # a specific CDB is named by its bank code, e.g. C6
        distinct = [w for w in name.split() if any(ch.isdigit() for ch in w) and "/" not in w]
        return distinct or ["CDB"]
    return [short.split()[0]]


def build_facts(metrics: dict, plan: dict, macro, master: dict) -> list[Fact]:
    facts: list[Fact] = []

    def add(key, label, value, anchors):
        facts.append(Fact(key, label, value, anchors))

    reference, start = date.fromisoformat(metrics["reference_date"]), date.fromisoformat(metrics["window"]["start"])
    add("reference_date", "Data da carta", br.day(reference), [])
    add("month_start", "Início do mês analisado (o mês vai até a data da carta)", br.day(start), [])

    totals, cash = metrics["totals"], metrics["cash"]
    add("equity", "Patrimônio total", br.brl(totals["equity"]), ["patrimônio"])
    add("invested", "Total investido", br.brl(totals["invested"]), PORTFOLIO)
    add("cash", "Saldo parado em conta", br.brl(totals["cash"]), CASH)
    add("cash_share", "Saldo em conta, em % do patrimônio", br.pct(cash["share_of_equity_pct"], 1), CASH)
    add("cash_missed", "Quanto o saldo parado deixou de render no mês se rendesse 100% do CDI",
        br.brl(cash["cdi_income_missed"]), CASH + ["cdi", "rend"])

    month = metrics["month"]
    all_data = month["all_with_data"]
    add("month_return", "Rendimento no mês dos investimentos com dado público", 
        br.pct(all_data["return_pct"], 2, signed=True), PORTFOLIO)
    add("month_pnl", "Ganho no mês dos investimentos com dado público", br.brl(all_data["pnl"]),
        PORTFOLIO + ["ganho", "result"])
    add("month_coverage", "Parte do total investido com rendimento do mês calculado",
        br.pct(all_data["share_of_invested_pct"], 1), PORTFOLIO)
    add("stocks_return", "Rendimento no mês das ações", br.pct(month["stocks"]["return_pct"], 2, signed=True), ["ações"])
    add("stocks_pnl", "Ganho no mês das ações", br.brl(month["stocks"]["pnl"]), ["ações"])
    add("funds_return", "Rendimento no mês dos fundos com cota pública",
        br.pct(month["funds"]["return_pct"], 2, signed=True), ["fundos"])
    add("funds_pnl", "Ganho no mês dos fundos com cota pública", br.brl(month["funds"]["pnl"]), ["fundos"])

    bench = metrics["benchmarks"]
    add("cdi", "CDI no mesmo período", br.pct(bench["cdi"]["return_pct"], 2), ["cdi"])
    add("ibovespa", "Ibovespa no mesmo período", br.pct(bench["ibovespa"]["return_pct"], 2, signed=True), ["ibovespa"])
    ipca = bench["ipca"]
    ipca_month = f"{MONTHS[int(ipca['month'][5:7]) - 1]} de {ipca['month'][:4]}"
    add("ipca_month", f"IPCA de {ipca_month}, o último publicado na data da carta (é de outro mês: "
        "não comparar com o rendimento do mês)", br.pct(ipca["month_pct"], 2), ["ipca", "inflação"])
    add("ipca_12m", f"IPCA em 12 meses até {ipca_month}", br.pct(ipca["twelve_months_pct"], 2), ["ipca", "inflação"])

    comparisons = metrics["comparisons"]
    above = comparisons["all_with_data_minus_cdi_pp"]
    add("month_vs_cdi", f"Rendimento dos investimentos com dado público {'acima' if above >= 0 else 'abaixo'} do CDI",
        f"{br.number(abs(above), 2)} pontos percentuais", ["cdi"])
    stocks_gap = comparisons["stocks_minus_ibovespa_pp"]
    add("stocks_vs_ibovespa", f"Ações {'acima' if stocks_gap >= 0 else 'abaixo'} do Ibovespa",
        f"{br.number(abs(stocks_gap), 2)} pontos percentuais", ["ibovespa"])

    for row in metrics["allocation"]:
        label, anchors = CLASSES[row["asset_class"]]
        add(f"class_{row['asset_class']}", f"{label.capitalize()}, em % do patrimônio",
            br.pct(row["share_of_equity_pct"], 1), anchors)
    add("private_credit_share", "Fundos de crédito privado, em % do patrimônio",
        br.pct(metrics["concentration"]["private_credit_share_of_equity_pct"], 1), ["crédito privado"])

    for p in metrics["positions"]:
        if p.get("month_return_pct") is not None:
            add(f"return_{p['name']}", f"{short_name(p['name'])}: rendimento no mês",
                br.pct(p["month_return_pct"], 2, signed=True), anchors_for(p["name"], master.get(p["name"])))

    for m in plan["moves"]:
        name, anchors = short_name(m["asset"]), anchors_for(m["asset"], master.get(m["asset"]))
        verb = "Reduzir" if m["action"] == "reduce" else "Aplicar em"
        add(f"move_{m['candidate_id']}", f"{verb} {name}: valor sugerido", br.brl(m["amount_brl"]), anchors)
        if m["share_pct"]:
            add(f"share_{m['candidate_id']}", f"{name}: parte das aplicações sugeridas", f"{m['share_pct']}%", anchors)
    plan_totals = plan["totals"]
    if plan_totals["purchases_brl"]:
        add("purchases_total", "Total das aplicações sugeridas", br.brl(plan_totals["purchases_brl"]),
            ["aplica", "compra", "invest", "direcion", "aloc"])
    if plan_totals["reductions_brl"]:
        add("reductions_total", "Total das reduções sugeridas", br.brl(plan_totals["reductions_brl"]),
            ["redu", "resgat", "retir"])
    for name, row in plan["allocation_after"].items():
        label, anchors = CLASSES[name]
        add(f"after_{name}", f"{label.capitalize()} depois dos ajustes sugeridos, em % do patrimônio",
            br.pct(row["after_pct"], 1), anchors)

    if macro is not None:
        add("report_date", "Data do relatório Macro Mensal da XP usado no cenário",
            br.day(date.fromisoformat(macro.report_date)), [])
        for t in macro.themes:  # the projections may be cited as the report writes them
            add(f"scenario_{t.theme}", f"{t.theme}: {t.direction}. {t.summary}", t.evidence, THEMES[t.theme])
    return facts


def _reason_codes(reason: str, suitability: dict, stock_rules: dict) -> list[str]:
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
        points.append({"asset": short_name(review["asset"]),
                       "why": [REASONS_PT.get(c, "precisa de uma revisão").format(drop=drop) for c in codes]})
    return points


def hidden_assets(candidates: dict, master: dict) -> list[dict]:
    """Assets the letter must not mention yet: a matured bond the advisor must confirm first."""
    return [{"asset": r["asset"], "anchors": anchors_for(r["asset"], master.get(r["asset"]))}
            for r in candidates["reviews"] if r["action"] == "confirm_matured"]


def build_context(portfolio: dict, metrics: dict, candidates: dict, plan: dict, macro, master: dict,
                  universe: list[dict], legal_notice: str = "") -> LetterContext:
    statement = portfolio["statement"]
    stocks = [p["name"] for p in metrics["positions"] if p["kind"] == "stock"]
    tickers = set(stocks) | {master[s]["current_ticker"] for s in stocks if master.get(s, {}).get("current_ticker")}
    tickers |= {u["name"] for u in universe if u["kind"] == "stock"}
    reviewed = {r["asset"] for r in candidates["reviews"] if r["action"] == "review"}
    return LetterContext(
        client_first_name=statement["client_name"].split()[0],
        advisor_name=statement["advisor_name"],
        facts=build_facts(metrics, plan, macro, master),
        moves=[{"asset": short_name(m["asset"]), "anchors": anchors_for(m["asset"], master.get(m["asset"]))}
               for m in plan["moves"]],
        talk_points=[{"asset": short_name(a), "anchors": anchors_for(a, master.get(a))} for a in sorted(reviewed)],
        hidden=hidden_assets(candidates, master),
        known_tickers=tickers,
        legal_notice=legal_notice,
    )
