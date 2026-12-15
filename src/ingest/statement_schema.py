"""Schema of an account statement, as extracted by the LLM.

This is the contract between the LLM and the code. The same Pydantic model:
  1. generates the JSON schema sent to the model (OpenAI Structured Outputs), so the
     model cannot return a field we did not ask for or skip one we did;
  2. validates the JSON that comes back.

Each kind of asset has only the columns the statement shows for it. A stock has no
"invested value" field, so the model cannot copy a fund's value into a stock row:
the structure rules that mistake out instead of a check catching it later.

Every field is required but may be null. A value missing from the statement must
come back as null: a non-null field would push the model to invent something.
Whether a value is really mandatory is checked in code (statement_checks.py).
"""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

IsoDate = Annotated[str, StringConstraints(pattern=r"^\d{4}-\d{2}-\d{2}$")]


class _Strict(BaseModel):
    """Base of every model here: a field the schema does not have is an error."""

    model_config = ConfigDict(extra="forbid")


class Stock(_Strict):
    ticker: str = Field(description="Ticker, as written (e.g. LREN3).")
    position_value: float = Field(description="'Posição', in BRL.")
    allocation_pct: float = Field(description="'% Alocação', in percentage points (8.91% -> 8.91).")
    reported_return_pct: float | None = Field(description="'Rentabilidade (%)', in percentage points.")
    quantity: float | None = Field(description="'Qtd. total'.")
    avg_price: float | None = Field(description="'Preço médio', in BRL.")
    last_price: float | None = Field(description="'Último preço (R$)'.")
    investment_date: IsoDate | None = Field(description="'Data do investimento', YYYY-MM-DD.")


class Fund(_Strict):
    name: str = Field(description="Fund name, exactly as written.")
    position_value: float = Field(description="'Posição', in BRL.")
    allocation_pct: float = Field(description="'% Alocação', in percentage points.")
    reported_return_pct: float | None = Field(description="'Rentabilidade', in percentage points.")
    invested_value: float | None = Field(description="'Valor aplicado', in BRL.")
    net_value: float | None = Field(description="'Valor líquido', in BRL.")
    investment_date: IsoDate | None = Field(description="'Data do investimento', YYYY-MM-DD.")
    quote_date: IsoDate | None = Field(description="'Data da cota', YYYY-MM-DD.")


class FixedIncome(_Strict):
    name: str = Field(description="Bond name, exactly as written.")
    position_value: float = Field(description="'Posição a mercado', in BRL.")
    allocation_pct: float = Field(description="'% Alocação', in percentage points.")
    invested_value: float | None = Field(description="'Valor aplicado', in BRL.")
    investment_date: IsoDate | None = Field(description="'Data do investimento', YYYY-MM-DD.")
    application_date: IsoDate | None = Field(description="'Data aplicação', YYYY-MM-DD.")
    maturity_date: IsoDate | None = Field(description="'Data vencimento', YYYY-MM-DD.")
    rate: str | None = Field(description="'Taxa a mercado', copied exactly as written.")


class SectionTotal(_Strict):
    value: float = Field(description="Total in BRL shown for the section.")
    allocation_pct: float = Field(description="Allocation shown next to the section name.")


class Statement(_Strict):
    client_name: str = Field(description="Client name as written in the header.")
    account: str = Field(description="Account number ('Conta').")
    advisor_name: str = Field(description="'Nome do assessor'.")
    advisor_code: str = Field(description="'Código do Assessor'.")
    snapshot_date: IsoDate = Field(description="Date next to the account number, YYYY-MM-DD.")
    snapshot_time: str | None = Field(description="Time next to the account number, HH:MM.")
    total_equity: float = Field(description="Total shown in the header ('este é o seu patrimônio').")
    total_invested: float = Field(description="'Total investido'.")
    cash_available: float = Field(description="'Saldo Disponível'.")
    stocks_total: SectionTotal | None = Field(description="Totals of the 'Ações' section.")
    funds_total: SectionTotal | None = Field(description="Totals of the 'Fundos de Investimentos' section.")
    fixed_income_total: SectionTotal | None = Field(description="Totals of the 'Renda Fixa' section.")
    stocks: list[Stock] = Field(description="Every stock listed under 'Ações'.")
    funds: list[Fund] = Field(description="Every fund listed under 'Fundos de Investimentos'.")
    fixed_income: list[FixedIncome] = Field(description="Every bond listed under 'Renda Fixa'.")

    def sections(self) -> list[tuple[str, SectionTotal | None, list]]:
        """(section name, its total, its positions) for each kind of asset."""
        return [
            ("stocks", self.stocks_total, self.stocks),
            ("funds", self.funds_total, self.funds),
            ("fixed_income", self.fixed_income_total, self.fixed_income),
        ]


def asset_name(position: Stock | Fund | FixedIncome) -> str:
    """How an asset is named everywhere: a stock by its ticker, a fund or bond by its name."""
    return position.ticker if isinstance(position, Stock) else position.name


def response_schema() -> dict:
    """JSON schema sent to the model to force this exact structure."""
    return Statement.model_json_schema()
