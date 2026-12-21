# Monthly investment letter for XP middle-market clients

> **Enter AI Deployment case, v2.** One command turns a client's account
> statement, risk profile, the XP research report and market prices into a
> monthly letter in Portuguese, ready for the advisor to review and send.
> Every number in it was computed and checked by code.

```powershell
python run.py --client albert --date 2025-05-07
```

## Deliverables

| The case asks for | Where it is |
|---|---|
| The new monthly report, a letter in Portuguese | [deliverables/albert_letter_2025-05-07.pdf](deliverables/albert_letter_2025-05-07.pdf) (2 pages) |
| A short report (1 or 2 pages): the issues in v1, the rationale, what next with a full month | [docs/report.pdf](docs/report.pdf) ([source](docs/report.md)) |
| A revised language model workflow | The five LLM graphs in [rivet/monthly_letter.rivet-project](rivet/monthly_letter.rivet-project), run by the Python pipeline: [How it works](#how-it-works) |
| Supporting code and all files needed to run | This repository: [Quick start](#quick-start) |

The case's four questions for the meeting are answered in the short report:
the main issues with v1 (section 1), how the approach was chosen (section 2,
and each decision with its cost in [docs/decisions.md](docs/decisions.md)), the
rollout and how to measure impact (section 3), and what a full month would add
(section 4). [deliverables/](deliverables/README.md) also holds the advisor's
review sheet for Albert's letter and the letter of a made-up test client.

**Contents:**
[Deliverables](#deliverables) ·
[Why a v2](#why-a-v2) ·
[Quick start](#quick-start) ·
[How it works](#how-it-works) ·
[The advisor's loop](#the-advisors-loop) ·
[Project structure](#project-structure) ·
[Documentation](#documentation) ·
[Configuration](#configuration) ·
[Data and confidentiality](#data-and-confidentiality)

## Why a v2

XP wants each advisor to serve three times more clients with less than
R$ 1 million, and the monthly letter is how. Enter's MVP
(`data/original/v1_enter_challenge.rivet-project`) writes the whole letter from
three LLM summaries of the inputs. Its letter greets "João" when the client is
Albert, uses numbers that are in no input and has no legal notice (the short
report, [docs/report.md](docs/report.md), section 1).

v2 splits the work. **The LLM does only what needs language:** reading the
statement and the research, choosing among the allowed moves, writing. **Code
does everything that must be exact** (sums, returns, profile rules, amounts)
and **checks every LLM answer** before using it; an answer that fails its
checks twice stops the run. The v1 letter fails the v2 checks. The v2 letter
passes all 28, and its PDF 3 more. Then a second LLM gives the letter a
verdict, pass or fail, and code writes a sheet for the advisor.

## Quick start

**Requirements:** Python 3.12+ and Node.js 20+ (Rivet runs on Node). An
OpenAI API key is needed only to ask the model again: the LLM answers of the
two sample letters are in git, so a fresh clone gives the same letters
without one.

Windows (PowerShell):

```powershell
python -m venv .venv
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass   # this window only: Windows blocks the activate script by default
.venv\Scripts\activate
pip install -r requirements.txt
npm install
python -m playwright install chromium   # the browser that prints the PDF
copy .env.example .env    # then paste your key into OPENAI_API_KEY
```

macOS or Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
npm install
python -m playwright install chromium   # on Linux, add --with-deps for the browser's system libraries
cp .env.example .env      # then paste your key into OPENAI_API_KEY
```

The code has no Windows-only path; the letter's font travels inside the page, so
the PDF comes out the same on any system.

The case files live in `data/`, as described in [data/README.md](data/README.md).

```powershell
python run.py --client albert --date 2025-05-07
```

```
Client: albert | reference date: 2025-05-07 | output: output\albert\2025-05
  [done] statement   -> portfolio.json
  [done] metrics     -> metrics.json (6 alerts for the advisor)
    - [review] ARZZ3 +30,1% no mês pelo fechamento da B3 (07/04/2025 a 07/05/2025). Confirmar antes de enviar.
    - [review] O arquivo de preços do case dá outro mês para as ações: LREN3 +8,9% no arquivo ... HAPV3 +76,4% ...
    ...
  [done] macro_view  -> output\_monthly\2025-05\macro_view.json (report of 2025-02-06, 90 days before the letter)
    - selic rising, inflation above_target, activity slowing, brl weakening, commodity_prices falling, fiscal_risk rising
  [done] candidates  -> candidates.json (profile Moderado: 14 candidates, 3 items to review)
  [done] recommend   -> recommendations.json (5 moves: purchases R$ 77.300,00, reductions R$ 22.000,00)
  [done] letter      -> letter.json (28 checks passed, 826 words; text in letter.txt)
    - confirm before sending [matured_bond]: CDB BANCO C6 CONSIGNADO S.A. - SET/2024 venceu em 05/09/2024 ...
  [done] render      -> letter.pdf (2 pages, 3 checks passed; the page itself in letter.html)
  [done] email       -> email.eml (PDF attached; the advisor adds the client's address and sends)
  [done] judge       -> judge.json (passed 4 of 4: clarity pass, tone pass, no_pressure pass, explains_why pass)
  [done] advisor     -> revisao.html (open it to confirm, decide and send)
```

When the LLM answers are already cached, a run takes seconds and costs nothing.
The answers behind the two sample letters (Albert and the test client) are
versioned, so the first run of a clone reproduces them without a key; with
`--refresh`, the model is asked again and the key is needed. A first run also
downloads the CVM fund quotas (about 25 MB, an official portal); the other
public data it reads is in git.

| Command | What it does |
|---|---|
| `python run.py --client albert --date 2025-05-07` | Run the pipeline, reusing cached LLM answers |
| `python run.py --client beatriz --date 2025-05-07` | The made-up test client: aggressive profile, a month with losses ([data/clients/beatriz/README.md](data/clients/beatriz/README.md)) |
| `python run.py ... --refresh` | Ask the LLM again in every LLM step |
| `python run.py ... --refresh letter recommend` | Ask again only in the steps named (`statement`, `macro_view`, `recommend`, `letter`, `judge`) |
| `python scripts/rivet_demo.py --client albert --date 2025-05-07` | Copy the Rivet project with the run's inputs, to run the graphs in the Rivet app (see below) |
| `python scripts/build_test_client.py` | Write the test client's statement from its holdings (real B3 closes of 07/05/2025) |
| `python scripts/build_report.py` | Print the short report (`docs/report.md`) to `docs/report.pdf`, failing past 2 pages |
| `python scripts/collect_deliverables.py` | Copy the runs' letters to `deliverables/` and print Albert's advisor sheet to PDF |
| `python scripts/eval_letter.py --models gpt-4.1 gpt-4.1-mini --runs 5` | Measure one LLM step across models (also `eval_extraction`, `eval_macro_view`, `eval_recommend`) |
| `python scripts/eval_judge.py --models gpt-4.1 gpt-5.4-mini --runs 3` | Measure the judge on labeled letters: how much of what is broken it fails, how much of what is fine it passes |
| `pytest` | Run the 247 tests (no network, no LLM) |
| `ruff check .` and `ruff format --check .` | Lint and check the formatting |

### What a run writes

In `output/<client>/<YYYY-MM>/`:

| File | Contents |
|---|---|
| `portfolio.json` | The statement as a table, and the 50 checks it passed |
| `metrics.json` | Month returns, benchmarks (CDI, IPCA, Ibovespa), allocation, and alerts for the advisor |
| `candidates.json` | What the profile allows: each possible move with a minimum and maximum in BRL, and the items to review |
| `recommendations.json` | The plan: the model's reasoning, written before its choices (`analysis`); moves and amounts; why each move (the profile rule and the research quote behind it); the allocation after the moves; what the month leaves for the next letters; and its checks (27 for Albert) |
| `letter.json` | The letter as blocks, the fact sheet it was written from (each number with its source), its 28 checks, the alerts to confirm (by id), the points to talk about, and the advisor's decisions in effect |
| `letter.txt` | The letter as plain text |
| **`letter.pdf`** | **The letter for the client: A4, at most 2 pages, with three charts** |
| `email.eml` | The email that carries the letter, PDF attached and no recipient: the advisor opens it (Outlook opens it as a draft), adds the client's address and sends |
| `letter.html` | The page Chromium printed (open it in a browser to see the layout) |
| `render.json` | The PDF's pages, its 3 checks, and the charts left out to fit two pages, if any |
| `judge.json` | The judge's verdict (pass or fail) on four criteria, each with the weakest passage and a critique |
| **`revisao.html`** | **The advisor's review form: whether the letter is ready, what to confirm, why each suggestion, what the advisor may change** |
| `advisor.yaml` | Written by the advisor, not by the run: their decisions for this letter (see below) |
| `*_extraction.json`, `*_llm.json` | The LLM cache: the answer and, for every attempt, its tokens and failed checks |
| `graph_inputs/<graph>.json` | The exact inputs each Rivet graph received: what the model saw |
| `rivet_demo.rivet-project` | Only after `scripts/rivet_demo.py`: the Rivet project with this run's inputs |
| `*_rejected.json` | Only when a step was rejected: the answer and the checks it failed (and `letter_rejected.pdf` for a PDF) |

The research view is the same for every client in a month. It goes to
`output/_monthly/<YYYY-MM>/macro_view.json`.

### Open the graphs in the Rivet app

1. Install the Rivet desktop app from its
   [GitHub releases](https://github.com/Ironclad/rivet/releases/latest)
   (on Windows, `Rivet-Setup.exe`).
2. **File > Open Project** and pick `rivet/monthly_letter.rivet-project`. The
   five graphs are listed on the left: `extract_statement`, `read_macro_view`,
   `recommend`, `write_letter` and `judge_letter`. Each one reads its inputs (Graph Input),
   builds the prompt, calls the model with a JSON schema and returns the answer
   and the token usage (Graph Output).
3. To run a graph in the app, first set the OpenAI key in the app's
   **Settings > OpenAI** (it stays in the app, never in the project). Then
   open the copy made by `python scripts/rivet_demo.py --client albert --date 2025-05-07`
   (`output/albert/2025-05/rivet_demo.rivet-project`), pick a graph and press
   **Run**. In the app, Run gives each Graph Input its Default Value. The project
   in `rivet/` has none, because Python passes the inputs, so the copy fills in
   the inputs that run sent to each graph. The copy holds client data, so it
   stays in `output/`, which git ignores.

A change to a prompt in the app is saved in the project file. The next
`run.py` then asks the model again for that step only, because a step's
cache depends on its own graph.

## How it works

```mermaid
flowchart LR
    statement[/"Account statement"/] --> s1
    prices[/"Case price file (compared only)"/] -.-> s2
    public[/"Banco Central · CVM · Yahoo · Tesouro Direto"/] --> s2
    report[/"XP macro report"/] --> s3
    profile[/"Risk profile rules"/] --> s4

    s1["1 · Statement<br/>LLM + checks"] -- portfolio.json --> s2["2 · Month metrics<br/>code"]
    s2 -- metrics.json --> s4["4 · Profile rules<br/>code"]
    s3["3 · Research view<br/>LLM + checks<br/>once a month"] -- macro_view.json --> s4
    s4 -- candidates.json --> s5["5 · Plan<br/>LLM + checks"]
    s5 -- recommendations.json --> s6["6 · Letter<br/>LLM + checks"]
    s6 -- letter.json --> s7["7 · PDF + email<br/>code"]
    s7 --> s8["8 · Judge<br/>LLM + checks"]
    s8 -- judge.json --> s9["9 · Advisor sheet<br/>code"]
    s9 -. "advisor.yaml" .-> s4

    classDef llm fill:#fef3c7,stroke:#b45309,color:#000
    classDef code fill:#dbeafe,stroke:#1d4ed8,color:#000
    class s1,s3,s5,s6,s8 llm
    class s2,s4,s7,s9 code
```

| # | Step | Who does it | What the LLM cannot do |
|---|---|---|---|
| 1 | Statement to table | The LLM reads; code reconciles every total | Invent or copy a value: every number must be written in the statement |
| 2 | Month metrics | Code | — |
| 3 | Research view | The LLM reads, once a month for all clients | Write freely: 6 fixed themes, a direction from a closed list, and a quote copied word for word |
| 4 | Profile rules | Code (suitability is compliance) | — |
| 5 | Plan | The LLM chooses among the candidates | Choose outside the candidates, or do sums: code computes every amount, and checks the order (classes below their band first) and the spread (no product above 60% while its class has another as good) |
| 6 | Letter | The LLM writes | Use a number that is not in the fact sheet, or see the client's name and account |
| 7 | PDF | Code: HTML template, SVG charts, Chromium; then it reads the PDF back and checks it, and drafts the email. If the letter needs a third page, it prints again without a chart | — |
| 8 | Judge | A second LLM says, per criterion, whether the letter reads well for the client (pass or fail) | Change the letter, or judge without quoting the passage: code checks every quote is in the letter |
| 9 | Advisor sheet | Code | — |

Python runs the pipeline. The five LLM steps are graphs in one Rivet project
(`rivet/monthly_letter.rivet-project`). Python calls them through
`@ironclad/rivet-node` (`rivet/run_graph.mjs`, `src/llm/rivet.py`). Each step
in detail, with its rules and measurements, is in
**[docs/pipeline.md](docs/pipeline.md)**.

### Every LLM step works the same way

```mermaid
flowchart TD
    inputs["Step inputs"] --> cache{"Answer cached for these inputs<br/>and this graph?"}
    cache -- yes --> checks
    cache -- no --> graph["Run the Rivet graph<br/>gpt-4.1 · temperature 0 · JSON schema"]
    graph --> checks{"Checks in code"}
    checks -- all pass --> save["Save the result"]
    checks -- "failed, 1st attempt" --> retry["Run again, with the previous answer<br/>and the checks it failed"]
    retry --> checks
    checks -- "failed, 2nd attempt" --> stop["Stop the run<br/>save the failures in *_rejected.json"]
```

The pattern is written once, in `src/llm/checked_call.py`. Each step brings
only what is its own: the graph's inputs, the checks, and the advice for a
second attempt. A cached answer is checked again on every run, so a check that
becomes stricter also applies to answers saved before it.

## The advisor's loop

The project never sends a letter: the advisor does. Each run ends with
`revisao.html`, a review form for the advisor: what to confirm before sending,
each suggestion with its reason, what the judge flagged, and where each number
comes from. To change the letter, the advisor ticks boxes, the page writes
them as `advisor.yaml` (leave a suggestion out, keep a holding, confirm an
alert, a note on wording), and the same command runs again with every check.
The advisor chooses how the portfolio goes back to the profile, never whether:
a decision that would drift from the profile is refused before any model is
called. Details in [docs/pipeline.md](docs/pipeline.md), steps 4 and 9.

## Project structure

```
case_enter/
├── run.py                  Entry point: one client + one date = one letter
├── config/                 Decisions written once and reviewed by people (see config/README.md)
│   ├── profiles/moderado.yaml   The moderate profile as rules: bands, caps, R1 to R5
│   ├── profiles/arrojado.yaml   The aggressive profile, same shape (for the test client)
│   ├── universe.csv             What may be suggested to buy
│   ├── research_mapping.yaml    Macro theme + direction -> favorable / unfavorable segments
│   ├── asset_master.csv         Each holding's class, CNPJ and ticker history
│   └── letter.yaml              The letter's fixed texts (headings, greeting, signature, legal notice), the glossary, and the email's text
├── rivet/
│   ├── monthly_letter.rivet-project   The 5 LLM graphs: prompts, model, output schema
│   └── run_graph.mjs                  Runs one graph with @ironclad/rivet-node
├── src/
│   ├── paths.py            Where every input and output lives
│   ├── files.py            Read and write JSON, CSV and YAML; file hashes
│   ├── config.py           Loaders for config/
│   ├── format_br.py        Numbers, money and dates written the Brazilian way
│   ├── decisions.py        The advisor's decisions (advisor.yaml): read and checked
│   ├── llm/                rivet.py (bridge to Node) · checked_call.py (call, check, correct, stop) · evaluation.py
│   ├── qa/                 check.py (Check) · numbers.py (numbers in a text) · text.py (normalize) · compare.py (vs golden)
│   ├── market/             public_data.py: Banco Central, CVM, Yahoo and Tesouro Direto, cached in data/external/
│   ├── ingest/             Step 1: statement_schema.py · statement_checks.py · statement.py
│   ├── metrics/            Step 2: window.py · market_data.py · month.py
│   ├── research/           Step 3: macro_schema.py · macro_checks.py · macro_view.py
│   ├── rules/              Step 4: candidates.py
│   ├── recommend/          Step 5: plan_schema.py · plan_checks.py · plan.py
│   ├── letter/             Step 6: letter_schema.py · facts.py · names.py · brief.py · compose.py
│   │                               · letter_checks.py · letter.py
│   ├── render/             Step 7: charts.py (SVG) · fonts.py (the letter's own font) · html.py
│   │                               · pdf.py (print, fit in two pages, check) · email_draft.py · templates/
│   ├── judge/              Step 8: judge_schema.py · judge_checks.py · judge.py
│   └── advisor/            Step 9: sheet.py (revisao.html) · templates/ (page, style, the one script)
├── scripts/                eval_*.py: measure each LLM step (and the judge) · build_report.py · rivet_demo.py · build_test_client.py
│                           · collect_deliverables.py
├── deliverables/           The letters and the advisor sheet, copied from the runs (output/ is not versioned)
├── tests/                  247 tests; fixtures/ holds the hand-made golden files
├── CHANGELOG.md            Every change, newest first: what, why, who decided, how it was checked
├── CLAUDE.md               The coding agent's working memory: rules, decisions, checked facts, status
├── docs/
│   ├── decisions.md         Key decisions, trade-offs and known limits
│   ├── engineering.md       AI practices, evaluation, code design, tests, how this was built
│   ├── pipeline.md          Each step in detail, with its measurements
│   └── report.md            The case's short report (report.css, report.pdf)
├── data/                   Case inputs (see data/README.md); data/external/ is a download cache
└── output/                 What each run writes (not versioned, except the sample letters' LLM answers)
```

## Documentation

| Document | What it holds |
|---|---|
| [docs/report.pdf](docs/report.pdf) ([source](docs/report.md)) | The case's short report: the issues in v1, the approach, rollout and metrics, next steps (2 pages) |
| [docs/decisions.md](docs/decisions.md) | Each key decision with what it gains and gives up, and the known limits |
| [docs/pipeline.md](docs/pipeline.md) | Each step in detail: its rules, checks and measurements, and where each number comes from |
| [docs/engineering.md](docs/engineering.md) | AI engineering practices, how each LLM step was measured, code design, tests, and how this was built |
| [config/README.md](config/README.md) | The profile rules and every other choice in `config/` |
| [data/README.md](data/README.md) | The case files and where each came from |
| [CHANGELOG.md](CHANGELOG.md) | Every change: what, why, who decided, how it was checked |

## Configuration

| Setting | Where | Notes |
|---|---|---|
| OpenAI API key | `.env` → `OPENAI_API_KEY` | Never in code, in the Rivet project or in git |
| Model, prompt, temperature | Each graph in `rivet/monthly_letter.rivet-project` | gpt-4.1, temperature 0, chosen by measurement; `tests/test_rivet.py` fails if a graph's model or temperature changes or can be set at run time |
| Risk profile | `config/profiles/<profile>.yaml` | Assumptions are marked in the file |
| What may be bought | `config/universe.csv` | |
| Research theme → segment | `config/research_mapping.yaml` | The XP report is macro only: this translation is ours, and reviewable |
| Asset register (class, CNPJ) | `config/asset_master.csv` | A fund without a confirmed CNPJ gets no month return and an alert |
| Letter texts | `config/letter.yaml` | Headings, greeting, signature, legal notice, the glossary of market terms |
| Letter look | `src/render/templates/` (`letter.html.j2`, `letter.css`) | Page size, margins, type; the chart colors are in `src/render/charts.py` |
| The advisor's decisions for one letter | `output/<client>/<YYYY-MM>/advisor.yaml` | Written by the advisor; see [The advisor's loop](#the-advisors-loop) |

Every choice in `config/` is explained in [config/README.md](config/README.md).

## Data and confidentiality

- **The repository is private.** It versions the case files in `data/`, and
  the XP report forbids redistribution. It must never become public with
  them. See [data/README.md](data/README.md).
- **The case data are the truth of the letter, with one exception.** Anomalies
  become alerts for the advisor and are never fixed silently. The checks found
  that the statement's prices are really from April 2024 (the letter keeps its
  values) and that the case price file matches no date: the case calls it
  unfinished, and for HAPV3 it mixes a 2025 and a 2024 close (+76.4% in a
  month; the real month was +9.2%). So a stock's month return comes from the
  B3 closes, like a fund's from the CVM quota; the file is kept as it came, and
  the advisor sees the gap for each stock.
- **Public data** (Banco Central, CVM, Yahoo Finance, Tesouro Direto rates) is downloaded once and
  cached in `data/external/`. The small files the letters of 07/05/2025 read
  (Banco Central, Tesouro and Yahoo, about 90 KB) are in git, so a fresh clone
  needs no answer from Yahoo, whose library breaks now and then. Only the CVM
  files (about 25 MB, an official portal) are downloaded on the first run.
