# Monthly investment letter for XP middle-market clients

Proof of concept for the Enter AI Deployment case. For each client and reference
date, the workflow turns four inputs (account statement, risk profile, research
and prices) into a letter of up to two pages, in Portuguese, ready for the
financial advisor to review and send.

**Principle:** the LLM only does what needs language (reading the research,
choosing among allowed suggestions and explaining them, writing the letter).
Calculations, profile rules, validation and PDF rendering are code. Every number
in the letter is checked against the computed numbers before the advisor sees it.

> Status: work in progress. Step 0 (project setup) is done; the pipeline steps
> are being implemented one by one.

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

Python runs the pipeline. The LLM steps live in a Rivet project (`rivet/`),
called from Python through `@ironclad/rivet-node`.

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
python run.py --client albert --date 2025-05-07
```

Outputs go to `output/<client>/<YYYY-MM>/`.

## Tests

```
pytest
```
