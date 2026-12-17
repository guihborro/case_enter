"""What the LLM judge answers: a score from 1 to 5 per criterion, with a passage of the letter as evidence.

The criteria are fixed fields, so each one comes exactly once; the scale is
closed (1 to 5) and every level is described in the graph's rules. The
evidence is the weakest passage for the criterion, and the score is that
passage's level: one bad paragraph is not averaged away by good ones. Each
score comes after its evidence and its reason, so the model finds the passage
before it scores, and code can check that the passage is really there.
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

# Each criterion and what the advisor reads for it (Portuguese).
CRITERIA = {
    "clarity": "Clareza para quem não é do mercado",
    "tone": "Tom próximo e profissional",
    "no_pressure": "Sugere sem pressionar",
    "explains_why": "Explica o porquê de cada sugestão",
}
# A fifth criterion, "honesty" (losses told plainly, no contradiction), was measured
# and dropped: on letters spoiled on purpose it caught 0 of 4 (scripts/eval_judge.py,
# 17/12/2026). Code checks it instead: the month must name its largest loss and its size.


class Score(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evidence: str = Field(
        description="The weakest passage of the letter for this criterion, copied word for word (at least 5 words)."
    )
    reason: str = Field(description="One or two sentences in Brazilian Portuguese, for the advisor: why this score.")
    score: Literal[1, 2, 3, 4, 5] = Field(description="From 1 (poor) to 5 (excellent), on the scale of the rules.")


class Review(BaseModel):
    model_config = ConfigDict(extra="forbid")

    clarity: Score
    tone: Score
    no_pressure: Score
    explains_why: Score
