# Monthly investment letter for XP middle-market clients

Proof of concept for the Enter AI Deployment case. For each client and reference
date, the workflow turns four inputs (account statement, risk profile, research
and prices) into a letter of up to two pages, in Portuguese, ready for the
financial advisor to review and send.

**Principle:** the LLM only does what needs language (reading the research,
choosing among allowed suggestions and explaining them, writing the letter).
Calculations, profile rules, validation and PDF rendering are code. Every number
in the letter is checked against the computed numbers before the advisor sees it.

> Status: work in progress. Setup, statement to table, month calculation and
> profile rules are done; the other steps are being implemented one by one.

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
- **Cache.** The answer is reused while the statement, the Rivet project and
  the schema stay the same; `--refresh` calls the model again.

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

Albert: R$ 55,329.68 of cash above the band can go to Tesouro Selic, Tesouro
IPCA+ or a large bank's CDB; the matured CDB must be confirmed; MRFG3 (-16.4%,
dividends in 3 of 5 years) and HAPV3 (7 years listed, dividends in 2 of 5
years) are outside R1 and go to review, with no sale suggested; Riza is above
the private credit and single position caps, so part of it may be moved.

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
python run.py --client albert --date 2025-05-07            # add --refresh to ignore the cache
python scripts/eval_extraction.py --models gpt-4.1 --runs 5  # measure the extraction
```

Outputs go to `output/<client>/<YYYY-MM>/`.

## Tests

```
pytest
```

The tests use no network and no LLM: they check that the golden extraction
passes, that the mistakes the model really made are caught, the retry and cache
flow with canned answers, the month calculation with fixed market data
against the numbers verified by hand, both CVM file formats (before and after
CVM Resolution 175), and the profile rules on Albert's portfolio (the agreed
outcomes, limits, and a large drop that never turns into a sale).
