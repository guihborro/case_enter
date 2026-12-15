# Monthly investment letter for XP middle-market clients

Proof of concept for the Enter AI Deployment case. For each client and reference
date, the workflow turns four inputs (account statement, risk profile, research
and prices) into a letter of up to two pages, in Portuguese, ready for the
financial advisor to review and send.

**Principle:** the LLM only does what needs language (reading the research,
choosing among allowed suggestions and explaining them, writing the letter).
Calculations, profile rules, validation and PDF rendering are code. Every number
in the letter is checked against the computed numbers before the advisor sees it.

> Status: work in progress. Steps 1 to 6 (statement, month calculation,
> research view, profile rules, suggestions, letter) are done; the PDF is next.

## How it works

| Step | Output | Who does it |
|---|---|---|
| 1. Statement to table | `portfolio.json` | LLM extracts, code reconciles every total |
| 2. Month calculation | `metrics.json` | code |
| 3. Research view | `macro_view.json` | LLM, once per month for all clients |
| 4. Profile rules | `candidates.json` | code |
| 5. Suggestions | `recommendations.json` | LLM picks within the candidates, code validates |
| 6. Letter | `letter.json` | LLM writes, code checks every number |
| 7. PDF | `letter.pdf` | code |

Python runs the pipeline. The LLM steps live in a Rivet project
(`rivet/monthly_letter.rivet-project`), one graph per step, called from Python
through `@ironclad/rivet-node` (`rivet/run_graph.mjs`, `src/llm/rivet.py`).

Every LLM step follows the same pattern (`src/llm/checked_call.py`): run the
graph, check the answer in code, give the model one correction attempt with its
previous answer and the failed checks, and stop the run if it fails again. No
letter is better than a wrong letter. Answers are cached while the step's inputs
and its own graph stay the same, so reruns are free; `--refresh` asks again.

### Step 1: statement to table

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

### Step 2: month calculation

Code only (`src/metrics/month.py`), writing `metrics.json`. Public data is
downloaded once and cached in `data/external/` (`src/market/public_data.py`).

- **Window:** 07/04/2025 to 07/05/2025, one month back from the reference date
  (assumption: the price file does not say when its "last month price" is from).
- **Month return:** stocks from the case price file, as the case asks; funds from
  the daily quota the CVM publishes for each fund (the statement has no monthly
  figure for funds). Funds are found by CNPJ in `config/asset_master.csv`, written
  once and reviewed (see `config/README.md`). A fund without a confirmed CNPJ
  gets no return and an alert: a guessed CNPJ would put a wrong number in the letter.
- **Benchmarks:** CDI for the same window (Banco Central), Ibovespa for the same
  window (Yahoo Finance), and the latest IPCA **already published** on the
  reference date. The Banco Central series is indexed by reference month, so on
  7 May it already shows April's IPCA, published only on 9 May; the code uses
  March. A letter may only use what was public on its date.
- **Portfolio facts:** allocation by asset class (with cash), largest position,
  private credit share, and what the idle cash missed at 100% of the CDI.
- **Alerts for the advisor:** anything odd is flagged, never silently fixed:
  a matured bond still in the statement, statement quotes older than the month,
  a stock moving 30% or more in a month, a price that differs between statement
  and price file, a fund without CNPJ or quota, a ticker that changed.

Albert, 07/04 to 07/05/2025: assets with data (64% of the invested amount)
+3.02%, against CDI +1.00% and Ibovespa +6.22%; stocks +3.30% (R$ 1,925.97);
idle cash is 19.3% of equity and missed about R$ 749; 6 alerts.

### Step 3: research view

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

### Step 4: profile rules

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
IPCA+ or a large bank's CDB; the matured CDB must be confirmed; MRFG3 (-16.4%,
dividends in 3 of 5 years) and HAPV3 (7 years listed, dividends in 2 of 5
years) are outside R1 and go to review, with no sale suggested; Riza is above
the private credit and single position caps, so part of it may be moved. With
the research view, Brave I (credit grade not confirmed, and private credit
unfavorable while activity slows) moves from review to a possible reduction:
14 candidates and 3 items to review.

### Step 5: suggestions

Code has already decided what is allowed (the candidates, each with a minimum
and a maximum in BRL). The LLM (graph `recommend`, gpt-4.1, temperature 0)
chooses the plan: how much to reduce, how to split the month's purchases, and
one sentence per move. It sees only the allocation against the bands, the limits,
the macro view and the candidates: no name, no statement, no item under review.

- **Code does the math.** The LLM gives reductions in BRL and purchases as
  shares of the month's budget. Code computes the budget (cash above its band
  plus reductions, up to the monthly limit, rounded down to R$ 100) and each
  amount, so purchases always add up to it. When the LLM gave amounts in BRL,
  gpt-4.1 missed the total by R$ 10,000 in 5 of 5 runs, even after the
  correction showed the right number.
- **Checks** (`src/recommend/plan_checks.py`): 1 to 5 moves; each one a
  candidate of the right kind, chosen once, within its minimum and maximum;
  every reduction code asked for is in the plan (a profile limit the portfolio
  breaks: the LLM chooses how much, not whether); purchase shares add up to
  100%; no asset class ends further from its band; no numbers in the text, so
  every number in the letter comes from code.
- The items to review (MRFG3, HAPV3, the matured CDB) are not the LLM's: they
  go to the advisor exactly as code wrote them.

Measured with `scripts/eval_recommend.py` (5 runs each, 14/12/2026; there is no
golden plan, choosing is judgment):

| Model | Passed on 1st try | Accepted (≤ 2 tries) | Distinct plans |
|---|---|---|---|
| gpt-4.1 | 5/5 | 5/5 | 2 |
| gpt-4.1-mini | 0/5 | 0/5 | - |

gpt-4.1-mini put more into stocks than the equity class has room for, and wrote
numbers in the text. gpt-4.1 uses about 3,600 tokens (US$ 0.01) per client.

Albert's plan: reduce Riza and Brave by R$ 11,000 each (what can be reinvested
this month: more would only add to idle cash), and put R$ 77,300 into a large
bank's CDB (40%), Tesouro IPCA+ (40%) and Ibiuna (20%). Cash goes from 19.3% to
5.0% of equity, fixed income from 54.2% to 64.5% and multimarket from 3.0% to
7.0%, all inside their bands.

### Step 6: the letter

The LLM writes; code decides what may be said and checks every word.

- **Fact sheet** (`src/letter/facts.py`): every number the letter may use,
  computed and written the Brazilian way by code ("R$ 74.672,62", "+3,02%"),
  with what it measures and the words that name it ("saldo", "CDI", "MRFG3").
- **What the LLM sees** (graph `write_letter`, gpt-4.1, temperature 0): the fact
  sheet, the macro view with what each theme means for this portfolio, the
  plan, and the holdings to talk about with their reason in Portuguese. It does
  not see the client's name, account or statement, nor the matured CDB, which
  the advisor must confirm before any letter mentions it.
- **What it writes**: five short paragraphs, the three parts the case asks for
  (the month, the scenario and the portfolio, the adjustments) plus the
  holdings to talk about and a closing. Code adds the date, a neutral greeting
  (the statement does not say the client's gender), the table of moves, the
  signature, a note on how the numbers were made and the legal notice
  (`config/letter.yaml`).
- **Checks** (`src/letter/letter_checks.py`), on the whole letter as the client
  reads it: every number is a fact, keeps its sign and sits in a sentence that
  names what it measures (a right number given to the wrong thing fails);
  comparisons with the CDI and the Ibovespa keep their direction; no return of
  the month next to an IPCA of another month; greets the client and no one
  else; the legal notice; no promise of returns; no sale suggested for a holding
  to talk about (a fall asks for a talk, never a sale); no word about the
  matured CDB; only known tickers; every move and talk point present; quotes
  copied exactly from the report; plain paragraphs; Portuguese; at most 550
  words written by the LLM.
- **The v1 letter fails** these checks: numbers that are not in the data (3,5%,
  17,4%, Selic at 9%), "Prezado João" for a client called Albert, no legal
  notice, the matured C6 CDB, and none of the moves the profile asks for.
- What the advisor must check before sending (the HAPV3 price, the funds without
  CNPJ, the matured CDB, stale fund quotas) goes to `letter.json`, not to the
  letter.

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

## Setup

Requirements: Python 3.12+, Node.js 20+.

```
pip install -r requirements.txt
npm install
cp .env.example .env    # then paste your OPENAI_API_KEY
```

Put the case files in `data/` as described in [data/README.md](data/README.md).

## Run

```
python run.py --client albert --date 2025-05-07            # the letter text goes to letter.txt
python run.py --client albert --date 2025-05-07 --refresh letter   # ask the LLM again for one step (or all: --refresh)
python scripts/eval_extraction.py --models gpt-4.1 --runs 5  # measure the extraction
python scripts/eval_macro_view.py --models gpt-4.1 --runs 5   # measure the research reading
python scripts/eval_recommend.py --models gpt-4.1 --runs 5     # measure the plan (after run.py)
python scripts/eval_letter.py --models gpt-4.1 --runs 5        # measure the letter (after run.py)
```

Outputs go to `output/<client>/<YYYY-MM>/`; the macro view, shared by every
client, to `output/_monthly/<YYYY-MM>/`.

## Tests

```
pytest
```

The tests use no network and no LLM: they check that the golden extraction
passes, that the mistakes the model really made are caught, the retry and cache
flow with canned answers, the month calculation with fixed market data
against the numbers verified by hand, both CVM file formats (before and after
CVM Resolution 175), the macro view checks (quotes and numbers against the
report, the side column, the latest report before the letter), the profile
rules on Albert's portfolio (the agreed outcomes, limits, and a large drop that
never turns into a sale), the plan (amounts computed by code, every limit,
reductions that must be present, no numbers in the text), and the letter (a
letter that follows every rule passes, the v1 letter fails, and each rule
broken on purpose fails exactly its own check).
