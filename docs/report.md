# Monthly investment letter, v2: short report

<p class="subtitle">Enter AI Deployment case · XP middle-market clients · letter date 07/05/2025 · Guilherme, December 2026</p>

**In one line.** v1 asked an LLM to write the whole letter from summaries of the
inputs, so nothing in it could be trusted. v2 gives the LLM only the work that
needs language, computes every number in code, and checks every answer before
the advisor sees it. Albert's v2 letter passes 31 checks: 28 on its text and 3 on
its PDF. v1's letter fails the text checks.

## 1. Issues found in v1

**In the letter** (`v1_output_letter.docx`)

- **Wrong client.** It opens with "Prezado João", copied from an example in the
    prompt. The client is Albert.
- **Numbers no input supports.** A 3.5% return, 0.2 p.p. below an unnamed
    benchmark, and funds at 17.4%. The statement's "rentabilidade" is the return
    since purchase, not the month's.
- **Wrong facts.** HAPV3 and ARZZ3 "fell significantly", but both rose in the
    month, in the case's price file and at the B3 (+9.22% and +30.06%). It praises a
    CDB that matured eight months earlier. Its macro view is from another period
    (Selic "stabilizing at 9%", the real at 4.70); the XP report provided
    (06/02/2025) expects a Selic of 15.50% and IPCA of 6.1% in 2025.
- **No advice to act on.** Only "keep diversifying", and "optamos por não
    realizar realocações", as if the advisor managed the money, which they do
    not. Yet 19.3% of equity is idle cash, 43.6% is in private-credit funds, and
    two stocks fail the profile's own rules.
- **Missing pieces.** No legal notice, no benchmark (CDI, IPCA, Ibovespa), no
    visual element.

**In the workflow** (`v1_enter_challenge.rivet-project`)

- **Returns the inputs do not contain.** The prompt asks for monthly and
    benchmark returns that are in no input, and its sample output ("1.2% in May,
    +0.4 p.p.") shows how to make them up.
- **Summaries of summaries, crossed.** The letter is written from three
    summaries, so a wrong number cannot be traced to its source, and each one
    fills the wrong slot of the final prompt (the profile is read as the macro
    outlook, and so on). The letter still reads well: nothing would notice.
- **No safeguards.** No structured output, no check, no recommendation logic;
    four gpt-4o-mini calls at temperature 0.5 give a different letter on every run.
- **Not portable.** Inputs are read from absolute paths on another computer, and
    the output is plain text: any layout was done outside the workflow.

## 2. Approach and rationale

**Principle.** The LLM does the work that needs language; code does everything
that must be exact; nothing reaches the client unchecked. Each decision answers
an issue above, and each choice of model was measured.

| Step | Who does it | Why this split |
|---|---|---|
| 1 · Statement to table | LLM reads; code reconciles (50 checks) | The PDF text lost its layout, so reading it is language. The sums are not. |
| 2 · Month metrics | Code, with public data (CVM, Banco Central, Yahoo) | Returns, benchmarks and each asset's share of the result must be exact and sourced |
| 3 · Research view | LLM, once a month: closed list of directions + literal quote | Code checks every quote and number against the report |
| 4 · Profile rules | Code: rules written once in YAML; Tesouro bonds at the day's rate | Suitability is compliance: the same answer for every moderate client |
| 5 · Plan | LLM chooses among the candidates code allows (27 checks) | Judgment goes to the LLM; limits and amounts go to code |
| 6 · Letter | LLM writes from a fact sheet (28 checks) | Each number formatted by code, with a source and a word naming it; terms explained; it suggests, never orders |
| 7 · PDF | Code: HTML, its own font, 3 SVG charts, Chromium (3 checks) | Two pages on any computer: past that a chart is left out, never text; an email draft carries it |
| 8 · Judge | A second LLM: pass or fail, with a critique | Clarity, tone, pressure and a reason per move: what code cannot check |
| 9 · Advisor sheet | Code | What to confirm, why each suggestion, where each number comes from |

- **Check, retry once, fail closed.** Every LLM step calls, checks in code,
    retries once showing the failed checks, then stops. No letter is better
    than a wrong letter.
- **The LLM never does arithmetic.** The plan gives shares of the monthly
    budget, and code computes the amounts: with amounts in R$, gpt-4.1 missed
    the total in 5 of 5 runs.
- **Least data to the model.** The letter's LLM never sees the client's name,
    account or statement. A matured bond and data anomalies go to the advisor,
    not to the client.
- **Anomalies become alerts, never silent fixes.** The statement's prices are
    from April 2024, and the case price file matches no month: for HAPV3 it
    mixes a 2025 and a 2024 close (+76.4% in a month; +9.2% at the B3). So a
    stock's month comes from the B3 close, as a fund's from the CVM quota; the
    file stays as it came, and the advisor confirms each gap before sending.
- **Reading answers teaches the checks.** A letter said a higher Selic helps
    Riza, then suggested reducing it: a check now rejects that. Studies find
    LLM advisers crowd into a few products and prompting barely helps, so code
    checks the plan's order (classes below their band first) and spread (at
    most 60% of the month in one product while its class has another as good);
    the prompt follows OpenAI's GPT-4.1 guide. First try, in five situations:
    4 of 15 before, 23 of 25 after.
- **Models chosen by measurement**, against hand-made golden files with 5–10
    runs each. gpt-4.1 won all four steps; gpt-4.1-mini failed the plan in 5 of
    5 runs, and in 4 of 5 letters did not compare the month with the CDI.
- **A judge measured before it is trusted.** Pass or fail per criterion, with
    the weakest passage (checked by code) and a critique. On labeled letters it
    failed 85% of criteria broken on purpose and passed all sound ones
    (gpt-5.4-mini: 88%, 83%); a criterion that caught nothing became a code
    check. It points the advisor's reading, never blocks a letter.
- **The advisor decides, within the profile.** A review form writes
    `advisor.yaml`: remove a suggestion, keep a holding, confirm an alert, a
    note on wording. The advisor chooses how the portfolio goes back to the
    profile, never whether: a reduction fixing a cap or a band stays, each class
    below its band keeps a purchase. Every check runs again; free text never
    reaches the plan.
- **Hybrid by design.** Prompts live in Rivet graphs (versioned, English,
    temperature 0, JSON schema, locked by a test); Python does the rest.
    Answers are cached by inputs and graph, so a rerun costs nothing.

**Result for Albert.**

- **The month:** +5.33% on the assets with public data (87% of the invested
    total), against the CDI's 1.00%; stocks +17.34% against the Ibovespa's
    +6.22%, rebounding from the tariff fall of early April. No asset lost.
- **The plan:** reduce Brave by R$ 12,000 and Riza by R$ 10,000 (to go on
    next month), and invest R$ 77,300 (CDB 48%, Tesouro IPCA+ 2029 at
    IPCA + 7.47% 32%, Ibiuna 20%). Idle cash
    goes from 19.3% to 5.0%, the top of its band, and every other class ends
    inside its band. The two stocks outside the profile (MRFG3, HAPV3) become
    "let's talk", never "sell".
- **Cost:** about US$ 0.07 per letter with the judge, plus US$ 0.03 a month
    for the research view, shared by all clients. 247 automated tests; a
    made-up aggressive client with a month of losses ran with just a new
    profile.

## 3. Rollout and impact

- **Pilot, months 1–2.** About 20 advisors in shadow mode: letters are
    generated and reviewed, and nothing is sent automatically. Measure review
    time per client, edit rate, check failures, and advisors' blind pass/fail
    labels against the judge's, to calibrate it.
- **Controlled launch, months 3–5.** Randomize clients within each advisor's
    book (letter vs current practice), so advisor skill cancels out. Business
    metrics: NPS, net inflows and share of wallet, adoption of suggestions,
    meetings booked. Capacity: clients per advisor and time per client, the 3x
    goal.
- **Guardrails.** No letter is sent with a failed check; compliance samples
    letters every week; complaints and unsuitable suggestions are stop criteria.
- **Scale.** One batch a month, with the research read once for all clients,
    and cost and failures on a dashboard.

## 4. With a full month

- **Real data.** XP positions and official monthly returns through an API
    instead of a PDF statement, a complete fund register and corporate actions.
    This removes most of today's alerts.
- **Real recommendations.** Tesouro bonds are already named with the day's
    rate; CDBs and funds need XP's product shelf and model portfolios. Add the
    other profiles as YAML reviewed by compliance.
- **Advisor queue.** Today a sheet and a YAML file per letter; next, a queue of
    letters ordered by alerts and judge verdicts, whose buttons write the same
    decisions. The advisors' decisions feed the evaluation.
- **Evaluation at scale.** From five plan situations to 30–50 clients with
    edge cases on every prompt or model change; the judge calibrated on
    advisors' labels.
- **Operations.** A batch runner with retries and rate limits, an audit log per
    letter, an LGPD review.
- **Memory across months.** What was suggested and what the client did, so
    the next letter follows up.
