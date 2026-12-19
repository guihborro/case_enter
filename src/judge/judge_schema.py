"""What the LLM judge answers: pass or fail per criterion, with a passage of the letter and a critique.

Pass or fail, not a 1-5 score (since 18/12/2026). The 1-5 scale put almost every
letter at 3 in clarity, and a 3 says neither what is wrong nor whether to act.
The practice in LLM evaluation (Hamel Husain on LLM judges; Eugene Yan; the
CheckEval paper) is a binary verdict with a written critique: people agree more
on yes or no than on a 3 or a 4, the advisor knows what to read, and the judge
can be measured against labeled letters by the share of real problems it catches
(true positive rate) and of good passages it lets pass (true negative rate).

Each criterion is a fixed field, so it comes exactly once. Within it, the order
is evidence, critique, verdict: the model finds the weakest passage and writes
why before it decides, and code checks the passage is really in the letter.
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


class Verdict(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evidence: str = Field(
        description="The weakest passage of the letter for this criterion, copied word for word (at least 5 words)."
    )
    critique: str = Field(
        description=(
            "One or two short sentences in Brazilian Portuguese, for the advisor: what this passage does for "
            "the criterion; for a fail, the problem and what would fix it."
        )
    )
    verdict: Literal["pass", "fail"] = Field(description="fail when the passage breaks the criterion, else pass.")


class Review(BaseModel):
    model_config = ConfigDict(extra="forbid")

    clarity: Verdict
    tone: Verdict
    no_pressure: Verdict
    explains_why: Verdict
