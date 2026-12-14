# Monthly investment letter for XP middle-market clients

Proof of concept for the Enter AI Deployment case. For each client and reference
date, the workflow turns four inputs (account statement, risk profile, research
and prices) into a letter of up to two pages, in Portuguese, ready for the
financial advisor to review and send.

**Principle:** the LLM only does what needs language (reading the research,
choosing among allowed suggestions and explaining them, writing the letter).
Calculations, profile rules, validation and PDF rendering are code. Every number
in the letter is checked against the computed numbers before the advisor sees it.

> Status: work in progress. Steps 0 (setup) and 1 (statement to table) are done;
> the other pipeline steps are being implemented one by one.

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

The tests do not call the LLM: they check the golden extraction passes, that
the mistakes the model really made are caught, and the retry and cache flow
with canned answers.
