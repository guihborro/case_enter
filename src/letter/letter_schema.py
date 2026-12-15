"""What the LLM writes for the letter: one paragraph per part, in Portuguese.

The case asks the letter to say (1) how the portfolio did in the month, (2) how
the scenario may affect it, (3) how to consider adjusting it. Code adds the
rest: date, greeting, the table of moves, signature, notes and legal notice.
"""

from pydantic import BaseModel, ConfigDict, Field


class Letter(BaseModel):
    model_config = ConfigDict(extra="forbid")

    month: str = Field(description="How the portfolio did in the month. One paragraph.")
    scenario: str = Field(description="What the research expects ahead and how it may affect this portfolio. "
                                      "One paragraph.")
    suggestions: str = Field(description="How to consider adjusting the portfolio, following the plan. "
                                         "One paragraph; a table of the moves follows it.")
    talk_points: str = Field(description="The holdings to talk about with the advisor, and why. One paragraph.")
    closing: str = Field(description="One or two sentences inviting the client to talk. No signature.")


SECTIONS = ["month", "scenario", "suggestions", "talk_points", "closing"]
