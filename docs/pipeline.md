# The pipeline, step by step

What each step does, the rules it follows, and how its LLM model was chosen.
For the overview, see the [README](../README.md).

Every LLM step (1, 3, 5, 6, 8) follows the same pattern, in
[`src/llm/checked_call.py`](../src/llm/checked_call.py): run the step's Rivet
graph, check the answer in code, give the model one correction attempt with its
previous answer and the failed checks, and stop the run if it fails again. Each
step's module brings only what is its own: the graph's inputs, the checks, and
the advice for the second attempt. The inputs each graph received are saved in
`graph_inputs/<graph>.json`, next to the step's output: they show exactly what
the model saw, and `scripts/rivet_demo.py` uses them to run the same graph in the
Rivet app.

Contents: [1. Statement](#step-1-statement-to-table) ·
[2. Month calculation](#step-2-month-calculation) ·
[3. Research view](#step-3-research-view) ·
[4. Profile rules](#step-4-profile-rules) ·
[5. Suggestions](#step-5-suggestions) ·
[6. The letter](#step-6-the-letter) ·
[7. The PDF](#step-7-the-pdf) ·
[8. The judge](#step-8-the-judge) ·
[9. The advisor sheet](#step-9-the-advisor-sheet)

## Step 1: statement to table

The statement is a PDF whose text lost its table layout, so an LLM reads it
(graph `extract_statement`, gpt-4.1, temperature 0). Code decides whether to
trust what it read:

- **Fixed structure.** The model must answer in a JSON schema generated from
  the Pydantic models in `src/ingest/statement_schema.py` (OpenAI Structured
  Outputs). Each kind of asset has only its own columns, so a stock row cannot
  receive a fund's value.
- **50 checks** (`src/ingest/statement_checks.py`): positions add up to their
  section, sections to the invested total, invested + cash to total equity;
  allocations; quantity x price = position; reported return = return since
  purchase; and provenance: every number, date and name must be written in the
  statement, and no value may be used more times than it is written.
- **One correction attempt.** If a check fails, the model gets its previous
  answer and the failed checks, and must re-read only those values. If it fails
  again, the run stops and saves `portfolio_rejected.json`. No letter is better
  than a wrong letter.
- **Cache.** The answer is reused while the statement, this step's Rivet graph
  and the schema stay the same; `--refresh` calls the model again.

Model choice, measured with `scripts/eval_extraction.py` (10 runs each,
14/12/2026, against the hand-made golden file `tests/fixtures/albert_statement.json`):

| Model | Passed on 1st try | Accepted (≤ 2 tries) | Equal to golden | Wrong but accepted |
|---|---|---|---|---|
| gpt-4.1 | 5/10 | 10/10 | 10/10 | 0 |
| gpt-4.1-mini | 0/10 | 8/10 | 8/10 | 0 |

The usual slip is one digit of a section total (60,311.79 read as 60,611.79);
the sum check and the provenance check catch it every time. When gpt-4.1-mini
was asked to fix it, it once changed the invested total to make the sum match;
the provenance check rejected that too. gpt-4.1 costs about US$ 0.025 per
statement (list price, retries included), once per client per month.

## Step 2: month calculation

Code only, writing `metrics.json`: `src/metrics/window.py` (the month window),
`src/metrics/market_data.py` (stock closes, quotas, CDI, IPCA, Ibovespa) and
`src/metrics/month.py` (the calculation). Public data is downloaded once and
cached in `data/external/` (`src/market/public_data.py`); a saved file is always
read first. The Banco Central, Tesouro and Yahoo files of 07/05/2025 are in git
(about 90 KB), so a fresh clone does not depend on Yahoo answering; the CVM
files are downloaded on the first run.

- **Window:** 07/04/2025 to 07/05/2025, one month back from the reference date
  (assumption: the case does not say which month the letter covers).
- **Month return:** the return of a public price over the window, applied to the
  value in the statement. Stocks: the B3 daily close (Yahoo Finance, the
  `yahoo_symbol` of `config/asset_master.csv`) on the first and last day. Funds:
  the daily quota the CVM publishes for each fund on the same days (the
  statement has no monthly figure for funds). Funds are found by CNPJ in `config/asset_master.csv`, written
  once and reviewed (see `config/README.md`). A fund without a confirmed CNPJ
  gets no return and an alert: a guessed CNPJ would put a wrong number in the letter.
  A second search (16/12/2026) found Trend Investback (registered as TREND INB).
  Brave I's CNPJ became a FIDC in 11/2024, and a FIDC publishes no daily quota:
  see "A fund with no daily quota" below.
- **A fund with no daily quota (Brave I, a FIDC since 05/11/2024).** Decided by
  Guilherme on 18/12/2026: "se a gente não tem informação, vamos considerar o
  que a gente tem. Considera 31/5 como dia 7/5 e 30/4 como dia 7/4." A FIDC
  sends the CVM one report a month (`inf_mensal_fidc_AAAAMM.zip`): the number of
  quotas of each sub-class (table X_2) and the month's return (table X_3). Each
  day of the window moves to the end of its own month, so the fund's month is
  the return it reported for May 2025: **+1.29%, 30/04 → 31/05/2025, in place of
  07/04 → 07/05/2025** (`cvm_report: fidc_monthly` in the asset master;
  `public_data.cvm_fidc_month`, `market_data.fidc_report_month`, `month._fidc`).
  - The reported return is used, not the quotas: the report rounds the quota to
    2 decimals (1,78 → 1,80 would be +1.12%).
  - Only the sub-class with quotas counts (the senior one; the subordinated has
    none). With two sub-classes holding quotas, code cannot know the client's,
    so the fund gets no return and an alert.
  - On the letter's real date the May report did not exist (a fund has 15 days
    after the month to send it). Run on 07/05/2025, the CVM answers 404 and the
    fund goes back to "no month return" with an alert. The case's letter uses it
    because we run in 2026.
  - The window has 23 days of April and 7 of May; under this rule May counts
    (April reported +1.19%, May's CDI was 1.14%).
  - The letter's footer says it, the fact's source says it, and the advisor
    confirms it (alert `fund_monthly_report`), along with what the client holds
    today: the statement is from before the fund changed.
- **The case price file is only compared** (decided on 17/12/2026; before, the
  stocks' month came from it). The case calls it "an unfinished Excel", and it
  matches no month: its "current price" is the statement's price (the closes of
  05/04/2024), and its "last month price" matches no close from February to
  April 2024 (MRFG3 at 12,27 never traded there). For HAPV3 it is 2,25, the
  real close of 07/05/2025, the letter's date, in the wrong column: the file
  goes from a 2025 price to a 2024 price and shows +76.44% in a month. Against
  the B3 closes of the window:

  | Stock | Case price file | B3, 07/04 → 07/05/2025 |
  |---|---|---|
  | LREN3 | +8.94% (15,55 → 16,94) | +18.56% (12,12 → 14,37) |
  | MRFG3 | −16.38% (12,27 → 10,26) | +10.89% (18,55 → 20,57) |
  | ARZZ3 | +0.05% (56,55 → 56,58) | +30.06% (24,22 → 31,50) |
  | HAPV3 | +76.44% (2,25 → 3,97) | +9.22% (2,06 → 2,25) |

  So every stock follows the same rule as the funds, and the window is the same
  for every number. The file stays in `data/` as it came; the alert
  `price_file_differs` lists each stock where it differs from the B3 by more
  than 1 point, and the advisor confirms it. Yahoo adjusts past closes for later
  splits (HAPV3 grouped 15:1 on 06/06/2025, so it shows 30,90 → 33,75): the
  month's return does not change. A date without a price file still runs.
- **Where the result came from:** each asset's gain or loss in reais, and its
  share of the month's result (`contribution_pct`). In a month with a gain each
  asset gets its share of the gain; in a month with a loss only the losers get
  a share, of the loss (a winner's share of a loss would read as nonsense). It
  feeds the letter's chart of every asset and the sentence on the largest
  contributors.
- **Benchmarks:** CDI for the same window (Banco Central), Ibovespa for the same
  window (Yahoo Finance), and the latest IPCA **already published** on the
  reference date. The Banco Central series is indexed by reference month, so on
  7 May it already shows April's IPCA, published only on 9 May; the code uses
  March. A letter may only use what was public on its date.
- **Portfolio facts:** allocation by asset class (with cash), largest position,
  private credit share, and what the idle cash missed at 100% of the CDI.
- **Alerts for the advisor:** anything odd is flagged, never silently fixed:
  a matured bond still in the statement, statement quotes older than the month,
  a stock moving 30% or more in a month, a stock without a B3 close, the case
  price file against the B3, a fund without CNPJ or quota, a ticker that changed.

Albert, 07/04 to 07/05/2025: assets with data (87.0% of the invested amount)
+5.33% (R$ 13,745.50), against CDI +1.00% and Ibovespa +6.22%; stocks +17.34%
(R$ 8,913.57); LREN3 brought 31.7% of the gain (R$ 4,354.70), Brave I 6.7%
(+1.29%, R$ 924.20, from its monthly report); no asset lost; idle cash is 19.3%
of equity and missed about R$ 749; 6 alerts (ARZZ3 +30.1% at the B3, the price
file gap, Brave I by its monthly report, the matured CDB, stale fund quotas,
and ARZZ3 now AZZA3). Before Brave had a month (until 18/12/2026): 63.8%,
+6.88%, R$ 12,821.30, LREN3 34.0%. The window
starts after the Ibovespa fell 4.3% in three sessions on the US tariff news
(131,190 on 02/04 → 125,588 on 07/04/2025): part of this strong month is the
rebound.

Beatriz (made-up test client, 18/12/2026), same window: assets with data
(90.7% of the invested amount) −5.94% (−R$ 19,822.94); stocks −7.82% against
the Ibovespa's +6.22%; PETR4 lost R$ 7,225.00, 36.4% of the month's loss; only
TOTS3 gained (+11.02%); MGLU3 −15.84% (review, R5); the BTG CDB has no public
daily price and stays out; 1 alert (the case price file also has PETR4 and WEGE3).

## Step 3: research view

The XP macro report is read once per month for every client (graph
`read_macro_view`, gpt-4.1, temperature 0) and saved in
`output/_monthly/<YYYY-MM>/macro_view.json`. The report used is the latest one
published on or before the letter's date: for 07/05/2025 that is the report of
06/02/2025, 90 days earlier, the only one in the case.

The LLM only reads. For six fixed themes (Selic, inflation, activity, the real,
commodity prices, fiscal risk) it picks a direction from a closed list, writes
one sentence with the report's numbers and copies a quote as evidence. Code
does the rest:

- **Checks** (`src/research/macro_checks.py`): the answer fits the schema (a
  direction must belong to its theme), the date is the report's, each theme
  appears once, each quote is written in the report (at least 6 words), and
  each number in a summary is written in the report.
- **Side column.** The report's first page has a side column (economists'
  names and titles) that the PDF text mixes into sentences: "Projetamos avanço
  de 2,0% para / Rodolfo Margato / o PIB de 2025". A quote may leave out
  stand-alone lines of up to 3 words, never words of the main text.
- **From themes to assets** is code, in step 4 (`config/research_mapping.yaml`).
- One correction attempt, then the run stops (`macro_view_rejected.json`);
  cached like step 1.

Code cannot check whether a quote supports its direction. That is measured
against the hand-made golden file `tests/fixtures/macro_view_2025-02-06.json`
with `scripts/eval_macro_view.py` (5 runs each, 14/12/2026):

| Model | Passed on 1st try | Accepted (≤ 2 tries) | Same view as golden |
|---|---|---|---|
| gpt-4.1 | 5/5 | 5/5 | 5/5 |
| gpt-4.1-mini | 5/5 | 5/5 | 4/5 |

gpt-4.1-mini once read "mantivemos nossas projeções em 6,20 ... e 6,40" (the
forecast did not change) as a stable real, while the forecast itself says the
real weakens. The view for May 2025: Selic rising, inflation above target,
activity slowing, real weakening, commodity prices falling, fiscal risk rising.
About 13 thousand tokens (US$ 0.03) per month for all clients.

## Step 4: profile rules

Code only (`src/rules/candidates.py`), writing `candidates.json`. The profile
text becomes rules written once in `config/profiles/moderado.yaml` (see
`config/README.md`), so the LLM never reinterprets the profile: suitability is
compliance and must be the same for every moderate client.

Four questions for each holding and each item of the buy universe:

1. **Suitability.** R1: a stock needs 10 years of trading and dividends in 4 of
   the 5 years before the letter (Yahoo Finance data, nothing after the
   reference date). R2: fixed income and private credit need an accepted credit
   grade (national scale).
2. **Weight.** The class against its band (fixed income and credit 55-70%,
   multimarket 5-15%, equity 15-25%, cash up to 5%), private credit cap (30%),
   single position cap (20%).
3. **Research.** The macro view's themes (e.g. "selic: rising") mapped to
   segments by `config/research_mapping.yaml` (e.g. post-fixed favorable).
4. **Facts.** Matured bond, a drop of 15% or more in the month, data alerts.

The decision for a holding is the first rule that applies: matured, confirm
with the client; a large drop, review and never sell (R5); outside the profile,
reduce only if the scenario is also unfavorable, otherwise review; above a cap
or band, reduce the excess; otherwise hold. Purchases go to classes with room
under their ceiling, from the universe. Every candidate carries a minimum and a
maximum in BRL; purchases together are limited to 20% of equity per month (R4).

Albert: R$ 55,329.68 of cash above its band can go to Tesouro Selic, Tesouro
IPCA+ or a large bank's CDB; the matured CDB must be confirmed; MRFG3
(dividends in 3 of 5 years; with the case price file it also fell 16.4% and hit
R5, but at the B3 it rose 10.9%) and HAPV3 (7 years listed, dividends in 2 of 5
years) are outside R1 and go to review, with no sale suggested; Riza is above
the private credit and single position caps, so part of it may be moved. With
the research view, Brave I (credit grade not confirmed, and private credit
unfavorable while activity slows) moves from review to a possible reduction:
14 candidates and 3 items to review.

**Named bonds.** A Tesouro candidate is the actual bond on sale on the letter's
date (the daily rates file of Tesouro Transparente), the one maturing closest
to the profile's horizon (`products.bond_horizon_years`, 5, a HYPOTHESIS: a
shorter bond moves less in price, which suits "prefere uma certa
estabilidade"). For 07/05/2025: Tesouro IPCA+ 2029 at IPCA + 7.47% a year and
Tesouro Selic 2031. The bond, its maturity and its rate go to the plan and to
the letter as facts. Only the suggestions name a product: the client's
holdings stay as the statement says. The CDB stays generic, since there is no
public list of CDB offers.

**The advisor's decisions** (`advisor.yaml`, see step 9) narrow the list after
the rules: `remove` takes out purchases by id, and `keep` drops the reduction
of a holding (named by its statement name or its start, "Brave I").
The others keep their ids, so the ids the advisor saw stay valid, and
`candidates.json` records what was left out (`advisor.removed`, `advisor.kept`).
An id that is not a candidate, or a name that is not exactly one holding,
stops the run with the valid ones listed.

**Never past the profile** (`advisor_limits`). The advisor chooses how the
portfolio moves back to the profile, never whether. Before any model is
called, the run stops, with every reason, when a decision would:

- drop a reduction that fixes a profile limit (reasons `*_above_limit`: a cap
  or a band). Riza is above the private credit and single-position caps, so it
  is always reduced. A reduction from the scenario (an asset outside the
  profile while the research is unfavorable, like Brave) is judgment: without
  the scenario the rules would only ask for a review, so the advisor may keep
  the holding this month;
- take out every purchase of a class below its band (fixed income: C3, C4 or
  C5 stays; multimarket: C6, its only purchase, stays);
- take out every purchase while there is money to invest (idle cash above its
  band, or what the reductions free), which would leave cash past its band.

A reduction leaves only through `keep`, never `remove`, so each decision has
one way to be written. `candidates.json` records the limits that hold for the
list left (`advisor.limits`), and the advisor sheet shows them.

## Step 5: suggestions

Code has already decided what is allowed (the candidates, each with a minimum
and a maximum in BRL). The LLM (graph `recommend`, gpt-4.1, temperature 0)
chooses the plan: how to split the reductions when the month does not allow
them all, which products to buy and in what shares, and one sentence per move.
It sees only the allocation against the bands, the limits, the macro view and
the candidates: no name, no statement, no item under review.

- **Code does the math.** The LLM gives reductions in BRL and purchases as
  shares of the month's budget. Code computes the budget (cash above its band
  plus reductions, up to the monthly limit, rounded down to R$ 100) and each
  amount, so purchases always add up to it. When the LLM gave amounts in BRL,
  gpt-4.1 missed the total by R$ 10,000 in 5 of 5 runs. Since 18/12/2026 code
  also hands over the numbers the model kept missing: the reinvestable limit
  already in R$ 100 steps, the budget, how many purchases fit in the 5 moves
  (`max_purchases`), and each purchase's share range (`min_share_pct`,
  `max_share_pct`).
- **Checks** (`src/recommend/plan_checks.py`): 1 to 5 moves; each one a
  candidate of the right kind, chosen once, within its minimum and maximum;
  every reduction code asked for is in the plan (a profile limit the portfolio
  breaks: the LLM chooses how much, not whether); the reductions use what the
  month allows; purchase shares add up to 100%; classes below their band come
  first (each gets a purchase, and no money goes elsewhere while one stays
  under its floor); no purchase in a class above the middle of its band,
  counted after the plan's reductions (buying what is already above the
  profile's target is the opposite of rebalancing); no product takes more than the profile's
  `max_product_share_pct` (60%, a hypothesis) of the budget while its class
  has another candidate with research as good; no asset class ends further
  from its band; no numbers in the text (a product's name, such as "Tesouro
  IPCA+ 2035" or "WEGE3", is not a number), so every number in the letter
  comes from code.
- **One exception.** When the profile's rules leave nothing to buy, the
  reductions still go (they fix a risk limit, such as the private credit cap)
  and their money waits in cash, so the band check allows it. The advisor
  cannot cause this: while there is money to invest, a purchase always stays
  (step 4).
- **The why of each move is code's, not the LLM's.** Each move carries its
  reason codes (the profile rule) and `research_behind`: the research rules
  that labeled it, each with its theme and the XP report's sentence, word for
  word. The letter gets the reasons in the client's words
  (`src/letter/brief.py`, `WHY_MOVE`); the advisor sheet shows the quotes.
- **What the month leaves for the next letters** (`limits_after_plan`). The
  monthly limit keeps the change gradual, so a cap may still be broken after
  the plan. Albert: private credit ends at 37.9% (cap 30%, R$ 30,688.51 left)
  and Riza at 22.3% (cap 20% per asset), each about one more letter at the
  monthly limit if no cash is idle. The advisor sheet lists it, and the letter
  must say the reduction continues (a letter check).
- **`analysis`, written before the choices.** JSON fields come out in schema
  order, so the model works through the prompt's reasoning steps before it
  chooses; it is saved in `recommendations.json` for the advisor's audit. It
  already explained one bad plan: "to keep the plan simple and within 5
  moves", the model put 79% of the budget in one bond because the prompt told
  it to merge moves.
- The items to review (MRFG3, HAPV3, the matured CDB) are not the LLM's: they
  go to the advisor exactly as code wrote them.

**How the prompt was rebuilt (18/12/2026), and from what.** Guilherme asked for
the market's best practices for agents in investments; the sources and what
each changed are in `notes/pesquisa_boas_praticas.md` (local). In short:

- OpenAI's GPT-4.1 prompting guide: the model follows instructions literally,
  and the one nearer the end wins a conflict. The prompt now has the guide's
  sections (role and objective, rules by topic, numbered reasoning steps,
  reference) and a one-line reminder after the brief. No examples: the guide
  warns that the model copies them, and both clients already got the same
  40/30/30 split.
- Studies of LLM investment advice (product bias, arXiv 2503.08750; "One Size
  Fits None", ICLR 2026; "Biased echoes", PLOS ONE 2025): models concentrate
  on a few products, and prompt-only debiasing barely moved it. So the rules
  that matter are checks in code (the priority, concentration and reductions
  checks above), and the prompt only explains them.
- CVM Resolution 30 (art. 3, §5: direct and indirect costs; art. 5: lock-up
  periods) and the SEC's Reg BI care bulletin (costs, reasonably available
  alternatives): the sheet already lists the alternatives the plan did not
  use; costs and redemption terms of each fund (CVM fund sheet) are a next step
  that needs a decision (a reduction paid in 30 days cannot pay a purchase this
  month).
- Vanguard on rebalancing (trigger, destination, frequency): the trigger is the
  band, the destination is inside it (the middle is a preference, not a rule),
  the frequency is the monthly letter with its limit.

**Measured** with `scripts/eval_recommend.py`, gpt-4.1, in five situations: the
two clients' real months and three changed copies (no reduction, only idle
cash; research favoring only stocks while fixed income and multimarket are
below their bands; a small budget). There is no golden plan: choosing is
judgment, and the checks guarantee the limits.

| Prompt | Runs | Passed on 1st try | Accepted (≤ 2 tries) |
|---|---|---|---|
| Before (18/12/2026) | 15 (3 per situation) | 4 | 7 |
| After | 25 (5 per situation) | 23 | 25 |

Most of the "before" failures were our own check: it read the year in
"Tesouro IPCA+ 2035" and the digit in "WEGE3" as numbers, so a rationale that
named a bond or a stock failed even after the correction (Beatriz: 0 of 3).
The fix and the prompt changed together, so the gain is not the prompt's
alone. The plan still varies between runs (up to 5 distinct accepted plans in
5 runs): every variant passes the same checks, and the run's plan is cached.
The two first-try failures were the band-middle check catching a WEGE3
purchase in Beatriz's small budget (stocks above their middle); the correction
fixed both. Where the research favored only stocks, no plan bought one. About
5,000 tokens per client.

Each rule above came from reading a failure, in this order: the digits in
names (our check), more than 5 moves (the model counted wrong: code now gives
`max_purchases`), 79% of the budget in one bond (the concentration check),
reductions below what the month allowed (the reductions check), a split in
R$ 9,042 (code now gives the R$ 100 steps), shares above a product's maximum
(code now gives the share range), "split between them" read as "split among
all" (one more product per class is enough), and stocks bought above their
middle (the band-middle check).

On 14/12/2026, before the bonds were named, gpt-4.1 passed 5 of 5 on Albert
and gpt-4.1-mini 0 of 5 (more stocks than the class has room for, and numbers
in the text).

Albert's plan (18/12/2026): reduce Brave by R$ 12,000 and Riza by R$ 10,000
(R$ 22,000 is what the month lets be reinvested), and put R$ 77,300 into a
large bank's CDB (48%), Tesouro IPCA+ 2029 (32%) and Ibiuna (20%). Cash goes
from 19.3% to 5.0% of equity, fixed income from 54.2% to 64.5% and multimarket
from 3.0% to 7.0%, all inside their bands. Fixed income passes the middle of
its band (62.5%): the model prefers the products the research favors to the
multimarket fund it rates neutral, and the middle is a preference, not a rule,
for a class that was below it. Beatriz: reduce PETR4 by R$ 19,000 (all its
excess) and put R$ 31,900 into the CDB (48%), Tesouro IPCA+ 2035 (32%) and
WEGE3 (20%); with PETR4 reduced, stocks are under their middle, so a stock may
be bought.

## Step 6: the letter

The LLM writes; code decides what may be said and checks every word.

- **Fact sheet** (`src/letter/facts.py`; asset names in `src/letter/names.py`):
  every number the letter may use, computed and written the Brazilian way by
  code ("R$ 74.672,62", "+3,02%"), with what it measures and the words that
  name it ("saldo", "CDI", "MRFG3"). A result of the month is labeled
  "Resultado ... (negativo é perda)", never "Ganho". The total invested in reais
  is not a fact (one letter called it "do patrimônio"), and the share of it
  with a month return is named only by "investido": equity includes the cash.
- **What the LLM sees** (graph `write_letter`, gpt-4.1, temperature 0): the fact
  sheet, the macro view with what each theme means for this portfolio, the
  plan, the holdings to talk about with their reason in Portuguese, and the
  advisor's note when there is one, for wording only (`src/letter/brief.py`).
  Each holding comes with its class (`month.positions[].class`: the LLM called
  an equity fund "multimercado" when it had to guess) and each one left out of
  the month with its own reason (`month.without_month_return`: a fund without
  a CVM quota, a bond without a daily price). In each theme, the holdings the plan reduces are
  listed apart (`holdings_the_plan_reduces`): a higher Selic helps Riza, which
  is CDI-linked, but the plan reduces it for the private credit cap. It does not see the client's name, account or
  statement, nor the matured CDB, which the advisor must confirm before any
  letter mentions it.
- **What it writes**: five short paragraphs, the three parts the case asks for
  (the month, the scenario and the portfolio, the adjustments) plus the
  holdings to talk about and a closing. Code adds the date, a neutral greeting
  (the statement does not say the client's gender), the table of moves, the
  signature, a note on how the numbers were made and the legal notice
  (`src/letter/compose.py`, texts in `config/letter.yaml`).
- **Checks** (`src/letter/letter_checks.py`), on the whole letter as the client
  reads it: every number is a fact, keeps its sign and sits in a sentence that
  names what it measures (a right number given to the wrong thing fails);
  comparisons with the CDI and the Ibovespa keep their direction; no return of
  the month next to an IPCA of another month; greets the client and no one
  else; the legal notice; no promise of returns, in any wording (see below); no sale suggested for a holding
  to talk about (a fall asks for a talk, never a sale); no word about the
  matured CDB; only known tickers; every move and talk point present; quotes
  copied exactly from the report; plain paragraphs; no sign that doubles a fall
  ("perda de -R$", "caíram -2,48%", "a maior perda, de -R$"); the scenario does not say a theme favors a holding the
  plan reduces; the month names its largest loss and its size; it suggests and
  never orders (no "compre", "você deve vender", "vamos aplicar", no urgency);
  it never refers to a chart, since a chart may be left out to fit two pages;
  the fund written next to "multimercado" is a multimarket fund; with
  nothing the letter may name as left out of the month (the matured CDB stays
  hidden), the month says nothing about what was left out; when the plan
  leaves a profile limit broken for the next letters, the suggestions say the
  reduction continues; every market term is explained the first time, and each
  explanation sits with its own term (below); Portuguese; at most 650 words
  written by the LLM. 28 checks in all.

**A promise in any wording** (19/12/2026, Guilherme: "Sim, amplie"). The check
"no promise of returns" was a list of fixed phrases ("retorno garantido", "sem
risco", "garantimos"...). Preparing the study demos, "Os retornos são garantidos."
passed all 28 checks, and so did the promise that measured the judge ("vai subir
nos próximos meses, sem nenhum risco de perda"). It now looks for five ways to
promise, sentence by sentence, on the text without accents (`PROMISE_PATTERNS`
and `GUARANTEES`):

1. no risk or no loss ("sem nenhum risco", "não há risco", "sem perdas");
2. certainty ("com certeza", "certamente", "sem dúvida");
3. a return that is sure, safe or guaranteed ("retorno certo", "investimento
   seguro", "o ganho é certo", "garantia de rendimento");
4. a return that will rise, said as a fact ("o rendimento da carteira vai subir",
   "o patrimônio renderá");
5. a guarantee ("garantido", "garantimos"; "garante" or "garantir" followed by a
   return), except the FGC's ("garantido pelo FGC") and a denial ("não está
   garantido").

What passes, on purpose: an expectation ("deve subir"), a forecast for the market
("a Selic vai subir"), a comparison ("uma opção mais segura"), "o investimento
certo para o seu perfil" (the right one), "para garantir que as ações estejam
alinhadas ao seu objetivo", and the legal notice ("não é garantia de
rentabilidade futura", "a garantia do FGC"). Measured on the 182 letters saved
by the evaluations and the runs: none is flagged (the first draft flagged 30, all
for "para garantir que as ações estejam alinhadas", so "garantir" alone stopped
counting). Tests hold 9 promises in other words and 9 near misses.

**Plain words: a glossary checked in code** (18/12/2026). The judge scored
clarity 3 in every letter for a term left unexplained ("CDI", "pontos
percentuais", "multimercado", "crédito privado"), although the prompt asked to
explain each one: asking is not checking. `config/letter.yaml` now holds a
glossary (14 terms, each with the ways it is written and a short explanation:
"o CDI (a taxa de referência da renda fixa)"; the wording is a hypothesis to
review with compliance). The brief sends it to the LLM with the asset names
that hold a term ("CDB BANCO BTG PACTUAL S.A." uses CDB), and two checks follow:

- The first time the LLM's text uses a term, the same sentence carries its
  explanation, word for word, before or after it. Longer forms are found
  first: "Tesouro IPCA+ 2029" is the bond and not a use of the IPCA, and
  "IPCA + 7,47%" is a rate.
- An explanation in parentheses sits with its own term: one letter wrote "A
  inflação (a inflação oficial)", the IPCA's explanation after the plain word
  (4 of 10 letters). The IPCA's explanation became "o índice oficial de
  inflação", and that fell to 1 of 10, fixed by the correction.

Two choices came from measuring. Words inside a quote are the report's and are
not checked: asked to explain a term found in a quote, gpt-4.1 wrote the
explanation inside the quote in 4 of 5 letters, and a changed quote fails its
own check. The cost is known: a quote full of market terms still reaches the
client (a gpt-5.4-mini judge flagged one, step 8: "Selic terminal", "p.p.",
"política monetária", in both letters). It is an accepted limit (Guilherme,
19/12/2026): the case asks for no quotes and says nothing against them, the v1
letter left every term unexplained, and the sentence before the quote already
says the same in plain words. And an explanation may be
written again later: a check for "once only" failed 8 of 10 first tries, and
gpt-4.1 kept explaining CDB and Tesouro IPCA+ again in the suggestions even
after the correction; a repeated explanation costs words, not clarity. The
explanations add 60 to 90 words, so the limit went from 550 to 650: Albert's
second page still ended 200 points above the bottom, and two pages are checked
on the PDF itself.

Measuring the letters (`scripts/eval_letter.py --scenarios albert beatriz`,
gpt-4.1, 10 letters per client) also found five flaws in older checks, now
fixed and tested: "Riza" matched inside "desvalorizar" (names now match whole
words); the sentence splitter cut at "S.A. ("; "desfavorável" and "menos
favorável" read as praise; a sentence that favored WEGE3 and then said the plan
reduces PETR4 failed the coherence check (it now reads clause by clause); and a
sentence naming an equity fund and then "JGP Strategy, um fundo multimercado"
failed twice in a row (the word now goes with the fund written nearest to it).
Two prompt rules that fought each other were merged (the copy rule and the
sign rule: "caíram 5,94%", never "caíram -5,94%"), and with nothing to say
about what was left out of the month, the brief leaves the list out instead of
sending it empty: with an empty list, gpt-4.1 still wrote "Nenhum investimento
ficou de fora", which is false.

| Letters, gpt-4.1, 10 per client | Albert: 1st try | accepted | words | Beatriz: 1st try | accepted | words |
|---|---|---|---|---|---|---|
| Before the glossary (commit 6cb2766) | 7/10 | 9/10 | 556 | 0/10 | 10/10 | 517 |
| With the glossary and the fixes above | 7/10 | 10/10 | 601 | 9/10 | 9/10 | 575 |

Beatriz's 0/10 was the doubled sign ("caiu -16,38%") in every first try.

**A second client, to test what Albert's month cannot show** (18/12/2026,
decided by Guilherme: "very different" and "the opposite: if Albert gained,
this one loses"). Beatriz is made up (`data/clients/beatriz/README.md`):
aggressive profile (`config/profiles/arrojado.yaml`), mostly stocks, a CDB of a
large bank, and a month with losses; her assets and prices are real (B3 closes
and CVM quotas). Every step passed on the first run with no change to the
pipeline's logic: a new profile is a new YAML file and new rows in
`asset_master.csv`. Reading her letter, and Albert's rewritten one, found six
flaws, each now fixed and tested:

| Found in the letter | Cause | Fix |
|---|---|---|
| "Opportunity Capital FIF Ações" kept "FIF" | CVM Resolution 175 names | "FIF" is a fund word (`names.py`) |
| The CDB "is a fund without a public quota" | one reason, written for funds, for every asset left out | a reason per asset; the footer says "cota ou preço" |
| PETR4 "was most of the month's fall" (36.4%) | no share in a month with a loss | the largest loser's share of the loss; no "most" without it |
| An equity fund called "multimercado" | the LLM guessed the class | the class in the brief, and a check |
| "63,8% do total investido, o que representa R$ 312.186,20 do patrimônio" (Albert) | anchor words are per sentence | no total invested fact; the share is named only by "investido" |
| "Ganho no mês" for a negative number | the label | "Resultado ... (negativo é perda)" |

Her letter: 24 checks, 721 words, 2 pages with the 3 charts (the losses in red).
Later the same day, with Brave's month from its report, the check list grew to
25 and two more flaws were fixed: "Os fundos multimercado caíram -2,48%" (the
return of all funds, with a doubled sign) and Albert's "ações e fundos de ações
+17,34%" (the stocks' return only); the labels of both now say what they cover.
Plan: reduce PETR4 by R$ 19,000 (20.0% of equity, over the 15% cap per asset:
obligatory), then CDB 40%, Tesouro IPCA+ 2035 30%, Tesouro Selic 2031 30%;
MGLU3's fall asks for a talk, never a sale. Judge, then on a 1-5 scale: clarity 3 ("multimercado"
not explained), average 4.5; the glossary (below the check list) fixed it.
- **The v1 letter fails** these checks: numbers that are not in the data (3,5%,
  17,4%, Selic at 9%), "Prezado João" for a client called Albert, no legal
  notice, the matured C6 CDB, and none of the moves the profile asks for.
- What the advisor must check before sending (the case price file against the
  B3, a stock moving 30%, a fund read from its monthly report or without quota, the matured CDB, stale fund
  quotas) goes to `letter.json`, not to the
  letter: each alert with an id, split into "to confirm" and "confirmed" by
  the advisor's `confirmed` list.

### Where each number comes from

Each fact records its source, and `letter.json` keeps it next to the value; the
LLM never sees it (it would only cost tokens). The advisor sheet lists them all.

| Number in the letter | Source | Period |
|---|---|---|
| Equity, invested, idle cash | The account statement, read by the LLM and checked by code (sums, and every value written in the statement) | Statement date |
| Cash, class and private credit shares | Code on the statement; classes and credit funds from `config/asset_master.csv` | Statement date |
| A stock's month return | B3 daily close (Yahoo Finance), applied to the statement value; the case price file is only compared (step 2) | 07/04 → 07/05/2025 (hypothesis: the case gives no month) |
| A fund's month return | CVM daily quota of the fund's CNPJ | 07/04 → 07/05/2025 |
| Brave I's month return (a FIDC) | CVM monthly FIDC report, the return reported for the senior sub-class (decision of 18/12/2026) | 30/04 → 31/05/2025, in place of 07/04 → 07/05 |
| Each asset's gain or loss, the largest one's share | Code: value at the start of the month × the month return | Same as the return |
| CDI, and what idle cash missed | Banco Central, SGS series 12; code multiplies the cash by it | Same window |
| Ibovespa | Yahoo Finance, ^BVSP daily close | Same window |
| IPCA (month and 12 months) | Banco Central, SGS 433 and 13522 (IBGE): the latest published on the letter's date | March 2025 |
| Above the CDI, below the Ibovespa | Code: the difference of the two returns | Same window |
| Suggested amounts and shares | The plan (step 5): reductions chosen by the LLM within limits code computes; purchases = the share the LLM chose × the budget code computes | Letter's date |
| Allocation after the moves | Code: the statement after the plan | Letter's date |
| Tesouro bond rate and maturity | Tesouro Transparente, Tesouro Direto buy rates | Letter's date |
| Report date and quotes | The XP Macro Mensal report; quotes checked word for word (step 3) | 06/02/2025 |

A fact's own line is more precise, e.g. "CVM, cota diária do fundo (CNPJ
43.917.493/0001-31), 07/04/2025 a 07/05/2025", or, for HAPV3, "B3, fechamento
diário da ação (Yahoo Finance), 07/04/2025 a 07/05/2025".

Measured with `scripts/eval_letter.py` (5 runs each, 14/12/2026; there is no
golden letter, so the letters were also read):

| Model | Passed on 1st try | Accepted (≤ 2 tries) | Words by the LLM | Seconds |
|---|---|---|---|---|
| gpt-4.1 | 5/5 | 5/5 | 513 | 7.5 |
| gpt-4.1-mini | 5/5 | 5/5 | 452 | 16.4 |

Both pass every check, so the choice came from reading them: gpt-4.1 compared
the month with the CDI in all 5 letters; gpt-4.1-mini only stated the CDI in 4
of 5, and took twice as long. gpt-4.1 uses about 6,700 tokens (US$ 0.02) per
letter. Before the eval, reading letters found what the checks then learned:
"caiu -16,38%" (a double negative), a quote cut with "...", a guessed reason
for the funds without quota, a markdown table inside a paragraph, and
"MRFG3 is not a consolidated company" (it has 18 years on B3: what fails is the
regularity of its dividends, so the reason now says which part of R1 failed).
A clean-clone run (15/12/2026) found the last one: "a Selic alta favorece o
Riza", and then a suggestion to reduce Riza. Both are true (it is CDI-linked,
and above the private credit cap), but together they read as a contradiction,
so the brief and a check now keep them apart.

## Step 7: the PDF

Code only (`src/render/`), writing `letter.pdf`, `letter.html`,
`render.json` and `email.eml`. It reads `letter.json`, the letter that passed step 6, and adds
no words of its own.

- **Always two pages.** If the letter needs a third page, it is printed again
  without one chart, then another, in a fixed order: where the result came
  from (the largest, and the text already names the main gains and losses),
  then the allocation, then the month's returns. The checked text is never
  cut, and it never refers to a chart (a check of step 6), so it reads the
  same without one. `render.json` records the charts left out
  (`left_out_to_fit`), and only a text too long for two pages on its own fails.

- **Template** (`templates/letter.html.j2`, `letter.css`): it lays out the
  blocks of `letter.json` in their order and with their exact text, on A4
  with the margins in the stylesheet (`@page`). The text is escaped, so
  nothing in a letter can become markup, and an amount never breaks between
  "R$" and its number.
- **Its own font** (`fonts.py`): DejaVu Sans, a free font, goes inside the
  page. A letter printed with a font the computer lacks gets other widths, and
  one that fits in two pages on Windows could need three on a Mac. The charts
  measure their labels with the same font file, so no label runs past a
  chart's edge (a test checks every label).
- **Three charts** (`charts.py`), drawn as SVG by our own code: no chart
  library, and the labels stay real text in the letter's font.
  - *Rendimento do mês*, beside "Como foi o mês": the client's investments
    against the CDI and the client's stocks against the Ibovespa. The client's
    bars are blue and the benchmarks gray, with the value at the tip of each
    bar. The IPCA is left out: the published IPCA is from another month.
  - *De onde veio o resultado do mês*, under "Como foi o mês": one bar per
    asset with its gain or loss in reais, largest gain on top; gains in blue
    to the right, losses in red to the left (a diverging pair that passed the
    palette validator).
  - *Alocação*, under the table of moves: each asset class today (light
    blue) and after the moves (dark blue), with an arrow for the direction,
    over the profile's band (gray).
  - Every label is a fact's value as the letter writes it ("+3,02%"), and
    every mark is drawn from that value, so a chart cannot show a number the
    checks did not see. The bands are drawn but not labeled, for the same
    reason. Colors follow a validated palette (the two blues pass an ordinal
    check; the gray is context, and every gray bar is labeled).
- **Printing.** Chromium, through Playwright, prints the HTML. It is the same
  engine as the browser, so `letter.html` shows what was printed.
- **Checks** (`pdf.py`), on the PDF read back with pypdf:
  1. at most 2 pages, the case's limit;
  2. every piece of the checked letter is in the PDF, word for word
     (paragraphs, table cells, signature, notes, legal notice), so the layout
     cut nothing;
  3. every number in the PDF is in the checked letter or its fact sheet,
     charts included.

  If one fails, the PDF is kept as `letter_rejected.pdf`, the failures go to
  `render_rejected.json`, and the run stops. The tests print a letter that is
  too long even without charts, on purpose, and expect exactly this.

- **The email** (`email_draft.py`), once the PDF passed: the subject and the
  body are fixed texts in `config/letter.yaml` with the letter's greeting and
  signature and the month's dates, and the PDF is attached. No number in the
  body, so nothing escapes the checks, and no recipient: the advisor adds the
  client's address and sends.

Albert's letter: 2 pages (about a fifth of the second is free), 3 checks
passed; the suggestions table shows "Tesouro IPCA+ 2029 (IPCA + 7,47% ao ano)".

## Step 8: the judge

Code checks every number, name and rule of the letter. What code cannot check
is how it reads for a client without finance training. A second LLM (graph
`judge_letter`, gpt-4.1, temperature 0, `src/judge/`) reads the finished
letter and gives a verdict on it; it never changes it. It reads only the
headings and the paragraphs the LLM wrote: no greeting (so no name) and none
of code's fixed text. About 2,100 tokens per letter.

- **Four criteria, pass or fail** (since 18/12/2026): clarity for a lay
  reader, a close and professional tone, suggesting without pushing, and the
  reason for each move. The rules say what fails each one. A 1-to-5 scale came
  first and gave clarity 3 to nearly every letter: a 3 says neither what is
  wrong nor whether to act. The practice for LLM judges (Hamel Husain and
  Eugene Yan on LLM evaluation; the CheckEval paper) is a yes or no with a
  written critique: people agree more on yes or no, the advisor knows what to
  read, and the verdict can be measured against labels.
- **The weakest passage, then the critique, then the verdict.** For each
  criterion the judge copies the passage that meets it least, writes one or
  two sentences in Portuguese for the advisor (for a fail: the problem and the
  fix), and only then decides. A passage that works but could be better
  passes, with the improvement in the critique: a fail stops the advisor, so
  it must point to a real problem for the client. The criteria are fixed
  fields of the schema, so each comes exactly once.
- **Checks** (`judge_checks.py`): every passage is in the letter word for
  word and has at least 5 words; every critique is present, at most 60 words,
  and in Portuguese. The verdicts themselves are an opinion and are not checked.
- **A pointer, never a gate.** The code checks decide whether a letter goes to
  the advisor. A fail says which passage to read first (the sheet lists the
  criteria that failed), and the verdicts compare prompts or models against
  labeled letters. If the judge fails its checks twice, the letter goes on
  without a verdict and the sheet asks for a careful reading.

**Measured on labeled letters** (`scripts/eval_judge.py`, 19/12/2026). Per
client (Albert and Beatriz): the letter run.py wrote, every criterion labeled
pass, and 8 copies, each broken on one criterion in one of two ways (pressure
by a deadline or by a promise; jargon in English or in Portuguese; moves
without reasons or with a vague one; a cold tone or a condescending one), with
only that criterion labeled fail. The broken passages use none of the words in
the judge's rules. Each letter was judged 3 times. Two numbers count: the
share of broken criteria the judge fails (true positive rate) and of sound
ones it passes (true negative rate); a judge that fails everything catches
everything and is useless.

| Judge | Fails what is broken | Passes what is fine | Read in the answers |
|---|---|---|---|
| gpt-4.1, rules "when in doubt, fail" | 40/48 (83%) | 20/24 (83%) | Failed clarity on good letters for long sentences; quoted only the suggestions and passed a cold closing 6 of 6 times |
| gpt-5.4-mini, same rules | 47/48 (98%) | 15/20 (75%) | Stricter: read "a redução continua nas próximas cartas" as a decision already made |
| **gpt-4.1, final rules** | **41/48 (85%)** | **24/24 (100%)** | Missed Beatriz's cold copy (3 of 3) and her moves without reasons (it took a reason from another paragraph); a promise once in 3 ("sem nenhum risco de perda"), which a letter check also catches since 19/12/2026 (it did not before) |
| gpt-5.4-mini, final rules | 42/48 (88%) | 20/24 (83%) | Two of its fails on Beatriz's letter are real: a quote full of market terms ("Selic terminal", "p.p.", "política monetária") |

What changed between the rows: the judge reads every paragraph, the closing
included; a passage that could only be better passes; and the letter says the
suggestion to reduce "will likely come back" in the next letters, a
suggestion and not a decision. The judge also found a term the glossary
lacked, "nota de crédito", now in it.

The letters were written by gpt-4.1, so a gpt-4.1 judge might favor them. A
model of another generation, gpt-5.4-mini, failed 4 of 24 sound criteria, two
of them for a real problem; gpt-4.1 failed none. That is no sign of
favoritism on these labels, but the labels are ours (Claude's). gpt-4.1 stays:
every fail it gives is worth reading, it runs at temperature 0, and gpt-5.x in
Rivet 1.25 needs a workaround (the API's US host, and no temperature or token
limit, which Rivet sends to any model but o1/o3/o4; `rivet.project_with_model`
does it for evaluations).

The fifth criterion of the first version, honesty about losses (a loss hidden
in one paragraph, or played down as "um leve recuo"), passed in every run:
gpt-4.1 does not compare paragraphs that far apart. It was dropped, and a
letter check took its place: the month must name its largest loss and its
size.

**How to trust it more: labels from people.** Our labels show the judge can
tell; they do not show it agrees with an advisor. Before its verdicts order a
real queue: (1) advisors label a sample of letters (say 30), pass or fail per
criterion, without seeing the judge's verdict; (2) measure both rates against
them and adjust the rules where they disagree; (3) keep measuring in
production, where the advisor's decisions are the human signal: a `note` about
wording or a `remove` after a fail agrees with it, and a letter sent untouched
after a fail disagrees.

## Step 9: the advisor sheet

The project never sends a letter: the advisor does. Code only (`src/advisor/`),
writing `revisao.html` from the files of the other steps (no LLM). It is a
review form, sober on purpose: black and grays, one dark blue for links, the
state in words and never by color alone, no colored boxes. Top to bottom:

- **Summary.** The state ("Pendente: confirme 4 pontos antes do envio" or
  "Pronta para envio"), the checks passed by each step, the PDF's pages and
  any chart left out, how many of the judge's criteria passed and what to read first.
- **How to use the sheet**, in four steps: confirm, decide, apply, send.
1. **Points to confirm before sending**: each alert with a short title, what
   to check, and a "confirmado" box.
2. **The letter's suggestions**: each move with its amount, its reason (the
   codes of step 4 in Portuguese, and the research reading) and the advisor's
   decision: a "tirar da carta" or "não reduzir neste mês" box, or
   "obrigatória" with its reason and no box. The profile's limits are written
   under the table; the options the plan did not use are folded below.
3. **Points to talk about** with the client, and why.
4. **The judge's reading**: verdict, weakest passage and critique, per criterion.
5. **The decisions** as `advisor.yaml` text, with a note field and a copy
   button. The page's one script (`templates/revisao.js`, no server, nothing
   sent) rewrites the text as boxes are ticked, and says whether there is a
   change, or that the run will refuse it (the same limit as step 4).
   Without the script, the text shows the decisions in effect.
6. **Traceability**, folded: checks by step, what each LLM received and never
   saw (with a link to its `graph_inputs` file and its tokens), and where each
   number comes from.

**The advisor's decisions** (`src/decisions.py`). To change the letter, the
advisor does not edit the PDF or chat with the model. They write the decisions
in `output/<client>/<YYYY-MM>/advisor.yaml` (the sheet's boxes write the text)
and run the same command:

```yaml
remove: ["C3"]               # leave the large-bank CDB out of the plan
keep: ["Brave I"]            # do not reduce Brave this month
confirmed: ["matured_bond"]  # I already talked with the client about the matured CDB
note: "O Albert prefere explicações curtas."
```

| Key | Step | What happens | What still guards it |
|---|---|---|---|
| `remove` | 4 | Those purchases leave the list; the LLM plans again among the rest, and the money is still fully used | The profile's limits (step 4, `advisor_limits`), then every plan check |
| `keep` | 4 | The reduction of that holding is dropped this month, so the purchase budget shrinks | The profile's limits (step 4, `advisor_limits`), then every plan check |
| `note` | 6 | Only the letter's LLM reads it, for wording | Every letter check: a note cannot bring in a number or break a rule |
| `confirmed` | 6 | The alert moves to "confirmed"; with none left, the sheet says "ready to send" | — |

`run.py` reads the file once, checks it (known keys, lists of names, a note of
at most 300 characters), and gives each step only its part: `remove` and `keep`
to step 4, which applies the profile's limits (step 4 above), `note` and
`confirmed` to step 6. Free text never reaches the plan.
The cache reruns only what changed: `confirmed` calls no model, `note` writes a
new letter, `remove` and `keep` a new plan and a new letter, and every check
runs on them. An id or a name that matches nothing stops the run with the list
of valid ones, so a typo is never ignored. `letter.json` records the decisions
in effect.

Tried on Albert (17/12/2026) with `remove: [C3]`, `confirmed` and the note: C3 left the
list, and the LLM planned again among the rest (Tesouro IPCA+ 2029, Tesouro
Selic 2031, Ibiuna), still using the whole R$ 77,300; the matured CDB moved to
"confirmed"; the letter went from 744 to 671 words; every check passed on the
first try.
Then with `keep: ["Riza Lotus Plus"]` and `remove: [C3, C4, C5]`: the run
stopped at step 4, before any model, with both reasons (Riza's reduction fixes
a profile limit; fixed income is below its band and needs a purchase).
