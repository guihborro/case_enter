"""Schema of the plan the LLM chooses within the candidates (step 5).

The LLM gives only candidate ids, numbers it can judge and one sentence per move:
  - a reduction in BRL (one number, compared with the candidate's maximum);
  - a purchase as a share of the month's budget. Code computes the budget and the
    amounts: adding amounts up to an exact total is arithmetic, and models get
    it wrong (in our tests gpt-4.1 missed the total by R$ 10,000 again and again).
The asset, the action and the limits come from candidates.json, joined by code,
so the LLM can neither rename an asset nor turn a purchase into a sale.

'analysis' comes first: JSON fields are written in schema order, so the model
works through the prompt's reasoning steps before it chooses. gpt-4.1 is not a
reasoning model, and OpenAI's prompting guide for it recommends asking for the
steps (docs/pipeline.md, step 5).
"""

from pydantic import BaseModel, ConfigDict, Field


class Reduction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    candidate_id: str = Field(pattern=r"^C\d+$", description="Id of a reduce candidate, e.g. C1.")
    amount_brl: float = Field(
        description="Amount to reduce in BRL: a multiple of 100, between the candidate's min_brl and max_brl."
    )
    rationale: str = Field(description="One sentence in English, without numbers: why this move fits this client now.")


class Purchase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    candidate_id: str = Field(pattern=r"^C\d+$", description="Id of a buy candidate, e.g. C5.")
    share_pct: int = Field(
        description="Share of the month's purchase budget, in whole percent. The shares of all purchases add up to 100."
    )
    rationale: str = Field(description="One sentence in English, without numbers: why this move fits this client now.")


class Plan(BaseModel):
    model_config = ConfigDict(extra="forbid")

    analysis: str = Field(
        description="Written first: the reasoning steps of the prompt, in a few short English sentences. "
        "For the advisor's audit; numbers are allowed here."
    )
    summary: str = Field(description="One sentence in English, without numbers: the idea of the whole plan.")
    reductions: list[Reduction] = Field(description="Reductions, the most important first.")
    purchases: list[Purchase] = Field(description="Purchases, the most important first.")
