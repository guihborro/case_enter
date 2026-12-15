"""Schema of the house macro view, read from the research report by the LLM.

Each theme has a closed list of directions. The LLM only says, for example,
"selic: rising", with a quote from the report as evidence; the code then maps
that to favorable or unfavorable segments with config/research_mapping.yaml.
The translation from macro to asset classes is never left to the LLM.
"""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

IsoDate = Annotated[str, StringConstraints(pattern=r"^\d{4}-\d{2}-\d{2}$")]

DIRECTIONS = {
    "selic": ["rising", "stable", "falling"],
    "inflation": ["above_target", "within_target", "below_target"],
    "activity": ["accelerating", "stable", "slowing"],
    "brl": ["strengthening", "stable", "weakening"],
    "commodity_prices": ["rising", "stable", "falling"],
    "fiscal_risk": ["rising", "stable", "falling"],
}
Theme = Literal["selic", "inflation", "activity", "brl", "commodity_prices", "fiscal_risk"]
Direction = Literal[
    "rising",
    "stable",
    "falling",
    "above_target",
    "within_target",
    "below_target",
    "accelerating",
    "slowing",
    "strengthening",
    "weakening",
]


class ThemeView(BaseModel):
    model_config = ConfigDict(extra="forbid")

    theme: Theme = Field(description="Macro theme.")
    direction: Direction = Field(description="Expected direction over the next 12 months, per the report.")
    summary: str = Field(description="One sentence on what the report expects, with its numbers.")
    evidence: str = Field(description="A sentence copied word for word from the report that supports the direction.")

    @model_validator(mode="after")
    def direction_fits_theme(self) -> "ThemeView":
        """Each theme has its own directions: 'above_target' fits inflation, not the Selic."""
        if self.direction not in DIRECTIONS[self.theme]:
            raise ValueError(f"'{self.direction}' is not a direction of '{self.theme}': {DIRECTIONS[self.theme]}")
        return self


class MacroView(BaseModel):
    model_config = ConfigDict(extra="forbid")

    report_date: IsoDate = Field(description="Publication date of the report, YYYY-MM-DD.")
    themes: list[ThemeView] = Field(description="One entry per theme the report covers.")
