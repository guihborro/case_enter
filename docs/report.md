# Monthly investment letter, v2: short report

<p class="subtitle">Enter AI Deployment case · XP middle-market clients · letter date 07/05/2025 · prepared by Guilherme, December 2026</p>

**In one line.** v1 asked an LLM to write the whole letter from summaries of the
inputs, so nothing in it could be trusted. v2 gives the LLM only the work that
needs language, computes every number in code, and checks every answer before
the advisor sees it. Albert's v2 letter passes 22 checks: 19 on its text and 3 on
its PDF. v1's letter fails the text checks.

## 1. Issues found in v1

**In the letter** (`v1_output_letter.docx`)

- **Wrong client.** It opens with "Prezado João", copied from an example in the
    prompt. The client is Albert.
- **Numbers no input supports.** It reports a 3.5% return, 0.2 p.p. below an
    unnamed benchmark, and funds at 17.4%. The statement's "rentabilidade" is
    the return since purchase, not the month's.
- **Wrong facts.**
    - It says HAPV3 and ARZZ3 "fell significantly". In the month HAPV3 rose
        76.44% and ARZZ3 rose 0.05%; the stock that fell was MRFG3 (−16.38%).
    - It praises a CDB that matured eight months earlier.
    - Its macro view is from another period: Selic "stabilizing at 9%" and the
        real at 4.70. The XP report provided (06/02/2025) expects a Selic of 15.50%
        and IPCA of 6.1% in 2025.
- **No advice to act on.** It only says "keep diversifying", and "optamos por
    não realizar realocações", as if the advisor managed the money, which they
    do not. Meanwhile the portfolio is far from a moderate profile:
    - 19.3% of equity is idle cash;
    - 43.6% is in private-credit funds;
    - two stocks fail the profile's own rules.
- **Missing pieces.** There is no legal notice, no benchmark (CDI, IPCA,
    Ibovespa) and no visual element.

**In the workflow** (`v1_enter_challenge.rivet-project`)

- **Returns the inputs do not contain.** The LLM is asked to report monthly
    and benchmark returns that are not in the inputs. The prompt's sample output
    ("1.2% in May, +0.4 p.p.") shows it how to make them up.
- **Summaries of summaries.** The letter is written from three summaries, so a
    wrong number cannot be traced back to its source.
- **No safeguards.** There is no structured output and no check. Temperature
    0.5 gives a different letter on every run, and there is no recommendation
    logic.
- **Not portable.** Inputs are read from absolute paths on another computer,
    and the output is plain text: any layout was done outside the workflow.

## 2. Approach and rationale

**Principle.** The LLM does the work that needs language; code does everything
that must be exact; nothing reaches the client unchecked. Each decision answers
an issue above, and each choice of model was measured.

| Step | Who does it | Why this split |
|---|---|---|
| 1 · Statement to table | LLM reads; code reconciles (50 checks) | The PDF text lost its layout, so reading it is language. The sums are not. |
| 2 · Month metrics | Code, with public data (CVM, Banco Central, Yahoo) | Returns, CDI, IPCA and Ibovespa must be exact and sourced |
| 3 · Research view | LLM, once a month: closed list of directions + literal quote | Code checks every quote and number against the report |
| 4 · Profile rules | Code, with rules written once in YAML | Suitability is compliance: the same answer for every moderate client |
| 5 · Plan | LLM chooses among the candidates code allows (22 checks) | Judgment goes to the LLM; limits and amounts go to code |
| 6 · Letter | LLM writes from a fact sheet (19 checks) | Each number is formatted by code and must sit next to a word that names it |
| 7 · PDF | Code: HTML template, two SVG charts, Chromium (3 checks) | Professional layout, at most two pages, read back and checked |

- **Check, retry once, fail closed.** Every LLM step follows the same pattern:
    call, check in code, one retry showing the failed checks, then stop. No
    letter is better than a wrong letter.
- **The LLM never does arithmetic.** In the plan it gives shares of the
    monthly budget, and code computes the amounts. When it gave amounts in R$,
    gpt-4.1 missed the total in 5 of 5 runs.
- **Least data to the model.** The letter's LLM never sees the client's name,
    account or statement. A matured bond and data anomalies go to the advisor as
    notes, not to the client.
- **Anomalies become alerts, never silent fixes.** The checks found that the
    statement's prices are from April 2024, and that the price file mixes years
    for HAPV3, which explains 46% of the month's gain. The letter uses the case
    data, and the advisor is asked to confirm before sending.
- **Models chosen by measurement**, against hand-made golden files with 5–10
    runs each. gpt-4.1 won all four steps. gpt-4.1-mini failed the plan in 5 of
    5 runs, and in 4 of 5 letters it did not compare the month with the CDI.
- **Hybrid by design.**
    - Prompts live in Rivet graphs: versioned, in English, at temperature 0,
        with a JSON schema.
    - Python handles data, rules, checks and the PDF.
    - Answers are cached by inputs and graph, so a rerun costs nothing.
      Even at temperature 0 the model can vary: a fresh run split the same
      R$ 77,300 as 50/30/20 instead of 40/40/20. Each variant must pass the
      same checks, and the advisor gets one letter, not a moving target.

**Result for Albert.**

- **The month:** +3.02% on the assets with public data, against the CDI's
    1.00%; stocks +3.30% against the Ibovespa's +6.22%.
- **The plan:** reduce Riza and Brave by R$ 11,000 each, and invest R$ 77,300
    (CDB 40%, Tesouro IPCA+ 40%, Ibiuna 20%). Idle cash goes from 19.3% to 5.0%,
    the top of its band, and the other asset classes end inside theirs.
- **The two stocks outside the profile** (MRFG3, HAPV3) become "let's talk",
    never "sell".
- **Cost:** about US$ 0.06 per letter, plus US$ 0.03 a month for the research
    view, shared by all clients. The project has 119 automated tests.

## 3. Rollout and impact

- **Pilot, months 1–2.** About 20 advisors in shadow mode: letters are
    generated, advisors review and edit them, and nothing is sent automatically.
    - Measure review time per client, edit rate, check-failure rate and
        advisors' ratings.
- **Controlled launch, months 3–5.** Randomize clients within each advisor's
    book (letter vs current practice), so advisor skill cancels out.
    - Business metrics: NPS, net inflows and share of wallet, adoption of
        suggestions, replies and meetings booked.
    - Capacity metrics: clients served per advisor and time per client, the 3x
        goal.
- **Guardrails.**
    - No letter is sent with a failed check.
    - Compliance samples letters every week.
    - Complaints and unsuitable suggestions are stop criteria.
- **Scale.** One batch a month, with the research read once for all clients,
    and cost and failures on a dashboard.

## 4. With a full month

- **Real data.** Use XP positions and official monthly returns through an API
    instead of a PDF statement, a complete fund register and corporate actions.
    This removes most of today's alerts.
- **Real recommendations.** Use XP research's actual product lists and model
    portfolios, and add the other profiles (conservative, aggressive) as YAML
    files reviewed by compliance.
- **Advisor screen.** Show the letter and its alerts, with approve, edit and
    send buttons. The advisors' edits feed the evaluation.
- **Evaluation at scale.**
    - A golden set of 30–50 clients covering edge cases (a negative month, no
        stocks, nothing to adjust), run on every prompt or model change.
    - Blind ratings by advisors, and an LLM judge for tone calibrated against
        those ratings.
- **Operations.** A batch runner with retries and rate limits, an audit log for
    every letter, an LGPD review of what leaves XP, and a cheaper model wherever
    it measures equal.
- **Memory across months.** What was suggested last month and what the client
    did, so the next letter follows up.
