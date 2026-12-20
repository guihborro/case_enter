# Monthly investment letter for XP middle-market clients

> **Enter AI Deployment case, v2.** One command turns a client's account
> statement, risk profile, the XP research report and market prices into a
> monthly letter in Portuguese, ready for the advisor to review and send.
> Every number in it was computed and checked by code.

```powershell
python run.py --client albert --date 2025-05-07
```

**The case's short report** (issues in v1, the approach, next steps): [docs/report.md](docs/report.md), also as [PDF](docs/report.pdf).

**Contents:**
[Why a v2](#why-a-v2) ·
[Quick start](#quick-start) ·
[How it works](#how-it-works) ·
[The advisor's loop](#the-advisors-loop) ·
[AI engineering practices](#ai-engineering-practices) ·
[Key decisions and trade-offs](#key-decisions-and-trade-offs) ·
[Known limits](#known-limits) ·
[Project structure](#project-structure) ·
[Code design](#code-design) ·
[Configuration](#configuration) ·
[Evaluation](#evaluation) ·
[Tests and code quality](#tests-and-code-quality) ·
[Data and confidentiality](#data-and-confidentiality) ·
[How this was built](#how-this-was-built) ·
[Status](#status)

## Why a v2

XP wants each advisor to serve three times more clients with less than
R$ 1 million. The monthly letter explains (1) how the portfolio did in the
month, (2) how the scenario may affect it, and (3) which adjustments are worth
considering for the client's risk profile and the house research.

Enter's MVP (`data/original/v1_enter_challenge.rivet-project`) writes the whole
letter in one final prompt, from three LLM summaries of the inputs (four
gpt-4o-mini calls). Its letter for this client
(`data/original/v1_output_letter.docx`) greets "João" when the client is
Albert. It uses numbers that are in no input (3,5%, 17,4%, a Selic at 9%),
mentions a bond that matured eight months earlier, and has no legal notice. An
advisor sending three times more letters cannot check each one against the
statement.

v2 splits the work:

- **The LLM does only what needs language:** reading a statement whose table
  layout was lost, reading the research, choosing among the allowed moves, and
  writing.
- **Code does everything that must be exact:** sums, returns, profile rules,
  amounts, and the letter's fixed parts. It also **checks every LLM answer**
  before using it.
- **If an answer fails its checks twice, the run stops.** No letter is better
  than a wrong letter.

The v1 letter fails the v2 checks. The v2 letter passes all 28, and its PDF
passes 3 more: two pages at most, nothing cut, no number that was not checked.
Then a second LLM reads the finished letter and gives a verdict, pass or fail,
on how it reads (it never changes it), and code writes a sheet for the advisor: what to confirm before
sending, why each suggestion, and how to change the letter.

## Quick start

**Requirements:** Python 3.12+, Node.js 20+ (Rivet runs on Node), and an
OpenAI API key.

Windows (PowerShell):

```powershell
python -m venv .venv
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
  [done] letter      -> letter.json (28 checks passed, 783 words; text in letter.txt)
    - confirm before sending [matured_bond]: CDB BANCO C6 CONSIGNADO S.A. - SET/2024 venceu em 05/09/2024 ...
  [done] render      -> letter.pdf (2 pages, 3 checks passed; the page itself in letter.html)
  [done] email       -> email.eml (PDF attached; the advisor adds the client's address and sends)
  [done] judge       -> judge.json (passed 4 of 4: clarity pass, tone pass, no_pressure pass, explains_why pass)
  [done] advisor     -> revisao.html (open it to confirm, decide and send)
```

When the LLM answers are already cached, a run takes seconds and costs nothing.

| Command | What it does |
|---|---|
| `python run.py --client albert --date 2025-05-07` | Run the pipeline, reusing cached LLM answers |
| `python run.py --client beatriz --date 2025-05-07` | The made-up test client: aggressive profile, a month with losses ([data/clients/beatriz/README.md](data/clients/beatriz/README.md)) |
| `python run.py ... --refresh` | Ask the LLM again in every LLM step |
| `python run.py ... --refresh letter recommend` | Ask again only in the steps named (`statement`, `macro_view`, `recommend`, `letter`, `judge`) |
| `python scripts/rivet_demo.py --client albert --date 2025-05-07` | Copy the Rivet project with the run's inputs, to run the graphs in the Rivet app (see below) |
| `python scripts/build_test_client.py` | Write the test client's statement from its holdings (real B3 closes of 07/05/2025) |
| `python scripts/build_report.py` | Print the short report (`docs/report.md`) to `docs/report.pdf`, failing past 2 pages |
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
`revisao.html`, a review form for the advisor only, built by code from the
steps' files. It opens with the state ("Pendente: confirme 4 pontos antes do
envio" or "Pronta para envio") and four steps: confirm, decide, apply, send.
Then: the points to confirm, each with a box to tick; the suggestions, each
with its amount, its reason (the profile rule or research theme) and the
advisor's choice, or "obrigatória" when the profile requires it; the points to
talk about; the judge's verdicts with the weakest passages; the decisions; and,
folded, the checks by step, what each LLM received and where each number comes
from. Black and grays, the state in words, no traffic lights.

To change the letter, the advisor does not edit the PDF or chat with the model.
Ticking boxes in the sheet writes their decisions as `advisor.yaml` text (a
small script in the page; no server, nothing is sent). They copy it into
`advisor.yaml`, next to the letter, and run the same command:

```yaml
remove: ["C3"]               # leave the large-bank CDB out of the plan
keep: ["Brave I"]            # do not reduce Brave this month
confirmed: ["matured_bond"]  # I already talked with the client about the matured CDB
note: "O Albert prefere explicações curtas."
```

| Key | Step | What happens | What still guards it |
|---|---|---|---|
| `remove` | 4 | Those purchases leave the list; the LLM plans again among the rest, and the money is still fully used | The profile's limits (below), then every plan check |
| `keep` | 4 | The reduction of that holding is dropped this month, so the purchase budget shrinks | The profile's limits (below), then every plan check |
| `note` | 6 | Only the letter's LLM reads it, for wording | Every letter check: a note cannot bring in a number or break a rule |
| `confirmed` | 6 | The alert moves to "confirmed"; with none left, the sheet says "ready to send" | — |

**The advisor chooses how the portfolio goes back to the profile, never
whether.** Step 4 refuses, before any model is called, a decision that would
let the letter drift from the client's profile, and says why:

- a reduction that fixes a profile limit (a cap or a band) stays: Riza, above
  the private credit cap and the single-position cap, is always reduced. A
  reduction that comes from the scenario (Brave: rating not confirmed, and the
  research unfavorable to private credit) is judgment, so the advisor may keep
  the holding;
- a class below its band keeps at least one purchase: one of C3, C4 or C5 for
  fixed income, and C6, the only multimarket purchase;
- while there is money to invest, at least one purchase stays: idle cash
  above its band is outside the profile too.

The sheet marks what the profile requires as "obrigatória" with no box, and
warns at once when the ticked boxes would be refused.

The cache reruns only what the decisions change: `confirmed` calls no model,
`note` rewrites the letter, `remove` and `keep` choose a new plan and write a
new letter. An id or a name that matches nothing stops the run with the list of
valid ones, so a typo is never ignored. `letter.json` records every decision in
effect. Free text never reaches the plan.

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

## AI engineering practices

| Practice | How it is applied | Where |
|---|---|---|
| **LLM only where language is needed** | Math, rules, amounts and the letter's fixed parts are code. Five of nine steps use an LLM, and each one has a narrow job. | `run.py` (`STEPS`) |
| **Structured outputs** | Pydantic models generate the JSON schema sent to the model (OpenAI Structured Outputs). Closed lists (`Literal`) are used where a free word would be ambiguous. | `src/*/*_schema.py` |
| **Validate in code, never trust** | Every answer is checked before it is used: sums, provenance (every value is written in the source), quotes copied word for word, and every number of the letter. | `src/*/*_checks.py` |
| **Grounding** | The letter's LLM writes from a fact sheet that code computed and formatted. Each number must be a fact and sit next to a word that names it. Each market term is explained the first time it appears, with the words of a glossary kept in config. | `src/letter/facts.py`, `letter_checks.py`, `config/letter.yaml` |
| **Bounded self-correction** | One retry, with the previous answer and the failed checks, so the model fixes only what failed. | `src/llm/checked_call.py` |
| **Fail closed** | A rejected step stops the run and saves why. An older result is deleted so it is never mistaken for the current one. | `save_step_result` |
| **Least data to the model** | The letter's LLM never sees the client's name, account or statement. Items the advisor must confirm stay out of the prompt. | `src/letter/brief.py` |
| **Prompts as versioned code** | Prompts, model and schema live in Rivet graphs in the repository, in English, at temperature 0. The plan's prompt follows OpenAI's GPT-4.1 guide (role, rules, numbered reasoning steps, a reminder after the data) and the model writes its reasoning before its choices. | `rivet/`, `docs/pipeline.md` (step 5) |
| **Reproducible and cheap reruns** | The cache key is a hash of the inputs and of that step's graph, so a changed prompt invalidates only its own step. Tokens are logged for every attempt. | `src/llm/checked_call.py` |
| **Evals before decisions** | Golden files and N runs per model, counting first-try passes, accepted answers and matches with the golden file. Models are chosen by measurement. The plan is measured in five situations (both clients and three changed copies), since one client's month cannot show every failure. | `scripts/`, `src/llm/evaluation.py` |
| **LLM as a judge, measured first** | A second LLM gives the finished letter a verdict per criterion, pass or fail, quoting the weakest passage and writing a critique; code checks the quote. It is measured on labeled letters (good ones and copies broken on purpose): the share of broken criteria it fails and of sound ones it passes. A criterion stays only if it catches the broken copies (one did not, and was dropped). It points the advisor's reading; it never gates or edits. | `src/judge/`, `scripts/eval_judge.py` |
| **Human in the loop** | The letter suggests and never orders (a check rejects order language). Data anomalies go to the advisor as alerts. The advisor decides through `advisor.yaml`, within the profile's limits, and every check runs again. | `revisao.html`, `advisor.yaml` |
| **Traceability** | Every step writes a JSON file, and every number of the letter names its source (statement, CVM quota, Banco Central series, Tesouro Direto, the plan). | `output/`, `letter.json` → `facts` |
| **Secrets out of the code** | The API key lives only in `.env`, never in code, in the Rivet project or in git. | `.env.example`, `.gitignore` |
| **Deterministic tests** | Tests use canned LLM answers and fixed market data, so they run offline in seconds. | `tests/` |

## Key decisions and trade-offs

Each choice below gained something and gave something up. Who decided and
when is in [CHANGELOG.md](CHANGELOG.md); each step's details are in
[docs/pipeline.md](docs/pipeline.md).

| Decision | What it gains | What it gives up |
|---|---|---|
| **Code computes every number; the letter's LLM copies them from a fact sheet** | Every number in the letter is exact, has a source and is checked | Freer wording: a number must sit in a sentence with a word that names it, so some sentences read stiff. More code to keep |
| **Python for data, rules and checks; Rivet for the LLM calls** | The prompts stay in Enter's tool, visible as graphs; what must be exact is plain, tested Python | Two runtimes (Python and Node). Rivet 1.25 sends a temperature and a token limit to every model, so gpt-5.x would need a patch |
| **gpt-4.1 at temperature 0 in all five LLM steps, chosen by measuring** | It measured best in every step against gpt-4.1-mini (statement 10/10 accepted against 8/10, plan 5/5 against 0/5; [Evaluation](#evaluation)). With the cache, a rerun gives the same letter | Not the newest model. A new run may still choose another plan (every variant passes the same checks). As a judge, gpt-5.4-mini failed a few more broken letters (88% against 85%) but also failed sound ones (it passed 83%, against 100%) |
| **Check, one correction, then stop** | A failure is never hidden behind retries, and cost is bounded | A run can stop and need a person. Measured: 10 of 10 letters accepted for Albert, 9 of 10 for Beatriz |
| **The profile becomes rules written once (YAML); the LLM chooses only among the moves code allows** | Every moderate client gets the same limits, and a rule can be read and audited | The numbers are ours, since the profile text gives none: bands, caps, the 20% monthly limit, 60% per product, a 5-year bond horizon. XP's suitability policy should replace them |
| **The research is read, not obeyed: 6 themes, a direction from a closed list, a literal quote; theme → asset class in config** | The LLM cannot invent a view, and each direction cites the report | The mapping from theme to asset class is our judgment. The case has one report, from 06/02/2025, 90 days before the letter |
| **Stocks by the B3 close and funds by the CVM quota, not by the case's price file** | The real month: the file mixes 2024 and 2025 closes (HAPV3 +76.4% in the file, +9.2% at the B3) | It depends on public sources. The case's file is kept as it came, only compared, and the advisor confirms each gap |
| **Only data public on the letter's date** | No hindsight: March's IPCA (April's came out on 09/05), the February report, the Tesouro rates of 07/05/2025 | The IPCA is another month's, so it never shares a sentence with the month's return. One exception, Brave I ([Known limits](#known-limits)) |
| **Move gradually: purchases up to 20% of equity a month; reductions use all the month allows; what is left carries over** | Follows the profile's "no abrupt moves", and still takes idle cash from 19.3% to 5.0% of equity in one letter | Private credit is still above its 30% cap after this letter (37.93%; about one more letter), and the advisor sheet says so |
| **The letter suggests; the advisor decides, within the profile** | Matches the XP report's notice (the advisor does not manage the portfolio). A person decides, and every check runs again | One more step for the advisor. Free text never reaches the plan, so a request outside the profile is refused, not followed |
| **Least data to the letter's LLM** | No name, account or statement in its prompt | A neutral greeting ("Olá, Albert,": the statement gives no gender). The matured CDB waits for the advisor instead of going into the letter |
| **The judge points, never gates** | It shows the advisor what to read first | Its labels are provisional (written by Claude); advisors' blind labels should calibrate it before it orders a real queue |
| **Two pages, always: a chart goes, never text** | The case's limit holds for any client | A client with a long month may lose a chart (Albert keeps all three) |

## Known limits

- **Brave I's month comes from a report published after the letter's date.**
  A FIDC reports its return once a month, up to 15 days after the month ends,
  so on 07/05/2025 no report covered the letter's month. Rather than leave 23%
  of the invested total with no month, Guilherme chose to use the closest report
  we have and say so: May's, 30/04 → 31/05/2025 (+1.29%), in place of
  07/04 → 07/05. The letter's footer, the number's source and the advisor sheet
  say it. A run on the real date finds no report (the CVM answers 404) and
  shows Brave with no return, with an alert.
- **The month is our assumption:** 07/04 → 07/05/2025; the case does not say
  which month the letter covers.
- **The statement is really from April 2024:** its stock prices are the closes
  of 05/04/2024 and its fund quotas are of 04–05/04/2024. The letter keeps its
  values and applies the month's returns to them.
- **The profile's numbers are ours** (bands, caps, limits; see above), and so
  are the glossary's explanations: both to review with XP's compliance.
- **CDBs are generic.** There is no public list of bank offers, so the letter
  suggests "CDB de banco grande"; Tesouro bonds are named with the day's rate.
- **Fund fees are not compared.** The plan weighs the profile and the research,
  not management or performance fees.
- **The plan may vary between runs:** up to 5 distinct accepted plans in 5
  runs. Every one passes the same checks, and a run's plan is cached.
- **A quote from the report may carry market terms** ("Selic terminal",
  "p.p."): a quote must be literal, so its words skip the glossary check. The
  sentence before it says the same in plain words (accepted on 19/12/2026).
- **Code checks one kind of incoherence between scenario and plan:** praising
  what the plan reduces. Others are left to the judge and the advisor.
- **One client per run.** A monthly batch for every client is the next step
  ([docs/report.md](docs/report.md), section 4).
- **Tested on Windows.** The code has no Windows-only path and the letter's
  font travels inside the page, but macOS and Linux were not run.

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
│   └── letter.yaml              The letter's fixed texts (headings, greeting, signature, legal notice), the glossary and the email's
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
├── tests/                  247 tests; fixtures/ holds the hand-made golden files
├── CHANGELOG.md            Every change, newest first: what, why, who decided, how it was checked
├── CLAUDE.md               The coding agent's working memory: rules, decisions, checked facts, status
├── docs/
│   ├── pipeline.md          Each step in detail, with its measurements
│   └── report.md            The case's short report (report.css, report.pdf)
├── data/                   Case inputs (see data/README.md); data/external/ is a download cache
└── output/                 What each run writes (not versioned)
```

## Code design

**One package per step. The five LLM steps share the same shape:**

| File | Role | Example |
|---|---|---|
| `*_schema.py` | The contract with the LLM: a Pydantic model that becomes the JSON schema | `plan_schema.py` |
| `*_checks.py` | Pure functions that take an answer and return a list of `Check`s. No files, no network. | `plan_checks.py` |
| `<step>.py` | Thin glue: prepare the inputs, call `call_with_checks`, save with `save_step_result` | `plan.py` |

The code-only steps (`metrics`, `rules`, `render`) split the same way: loading
data apart from calculating, and the checks of the PDF in their own function.
Every step that produces something the client reads ends the same way: its
checks pass and it saves its result, or it saves why and the run stops
(`ChecksFailed`, `save_step_result` in `src/qa/check.py`).

This gives each kind of change one place. A letter rule goes in
`letter_checks.py`. A prompt goes in the Rivet graph. A profile limit goes in
`config/profiles/<profile>.yaml`. Nothing else moves.

**Dependencies point one way:**

```mermaid
flowchart TD
    run["run.py<br/>orchestration"] --> steps["Step packages<br/>ingest · metrics · research · rules · recommend · letter · render · judge · advisor"]
    steps --> shared["Shared<br/>llm · qa · market · config · decisions · paths · files · format_br"]
```

Steps never call each other's logic. They pass data through the JSON files
in `output/`, and they share only schemas. The advisor's decisions are read once
by `run.py`, and each step receives only its part as plain values (ids, names, a note). For example, `rules`,
`recommend` and `letter` read the `MacroView` model of `research`.

**Other conventions:**

- **Calculation apart from I/O.** `compute_metrics`, `build_candidates`,
  `plan_checks` and `check_text` take data and return data. Reading and
  writing files happens at the edges, in the `build_*` functions. This is why
  the tests need no network.
- **External sources are parameters.** The Yahoo lookup (`facts_source`) and
  the Rivet project (`project_file`) are passed in, so tests and evaluations
  can pass fixed ones.
- **Small functions named for what they return.** Every module, class and
  function has a docstring that says why, not only what, and has type hints.
  Ruff enforces the docstrings (rule `D1`).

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

## Evaluation

Each LLM step was measured before its model was chosen (`scripts/eval_*.py`,
14/12/2026). A run counts as "accepted" when it passes every check within two
attempts.

| Step | Model | 1st try | Accepted | Quality | Alternative measured |
|---|---|---|---|---|---|
| Statement | gpt-4.1 | 5/10 | 10/10 | 10/10 equal to the golden file | gpt-4.1-mini: 8/10 accepted |
| Research view | gpt-4.1 | 5/5 | 5/5 | 5/5 same view as the golden file | gpt-4.1-mini: 4/5 same view |
| Plan | gpt-4.1 | 5/5 | 5/5 | 2 distinct plans in 5 runs | gpt-4.1-mini: 0/5 accepted |
| Letter | gpt-4.1 | 5/5 | 5/5 | Compared the month with the CDI in 5/5 | gpt-4.1-mini: compared with the CDI in 1/5, twice as slow |
| Judge (19/12/2026) | gpt-4.1 | 54/54 | 54/54 | Failed 41 of 48 criteria broken on purpose (85%) and passed 24 of 24 sound ones (100%), 3 runs per letter. A fifth criterion (honesty about losses) caught 0 of 4 and was dropped: a letter check covers it | gpt-5.4-mini: 88% and 83% |

At list prices, a letter costs about US$ 0.07 (≈16 thousand tokens with the judge), plus
US$ 0.03 a month for the research view, which all clients share. Rivet's own
cost field came out 1,000 times too small, so only tokens are logged. The
details, and what reading the answers taught the checks, are in
[docs/pipeline.md](docs/pipeline.md).

**A second client** (18/12/2026). Beatriz is made up (real assets and prices):
aggressive profile, mostly stocks, and a month with losses, the opposite of
Albert's. Her letter ran with a new profile file and no change to the pipeline's
logic, and reading it found six flaws Albert's month could not show (a CDB
called a fund, an equity fund called multimarket, "most of the fall" for 36%, a
total given to the wrong thing). Each became a fix and a test; the list is in
[CHANGELOG.md](CHANGELOG.md) and [docs/pipeline.md](docs/pipeline.md).

## Tests and code quality

```powershell
pytest                    # 247 tests, a few seconds
ruff check .              # lint: errors, likely bugs, imports, docstrings
ruff format --check .     # formatting
```

The tests use no network and no LLM. They cover the following:

- The golden extraction passes, and the mistakes the model really made are
  caught.
- The retry, rejection and cache flow, using canned answers.
- The month calculation, against numbers verified by hand.
- Both CVM file formats.
- The research checks.
- The profile rules on Albert's portfolio.
- Every limit of the plan.
- The letter: a letter that follows every rule passes, the v1 letter fails,
  and each rule broken on purpose fails exactly its own check.
- The PDF: chart labels are facts, the page shows every piece of the letter,
  charts are left out one at a time until the letter fits, and a text too long
  for two pages on its own is printed, rejected and kept aside. These tests use
  Chromium and are skipped if it is not installed.
- The judge: every passage must be in the letter, critiques short and in
  Portuguese, the verdict is pass or fail, and an answer that fails twice
  leaves the letter with no verdict.
- The advisor's decisions: a malformed file, a name that matches nothing, or
  a decision past the profile (a required reduction, the last purchase of a
  class below its band, every purchase while there is money to invest) stops
  the run; `remove` and `keep` change the candidates and the plan checks;
  `confirmed` and `note` reach only the letter; the sheet shows every part,
  and the decisions text it starts from is a valid `advisor.yaml`.

Lint and test settings are in `pyproject.toml`.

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

## How this was built

Enter's email welcomed AI tools, and this project was built with one:
Guilherme worked with Claude Code, Anthropic's coding agent, from 14/12 to
21/12/2026, and every commit names it as co-author.

- **Who did what.** Guilherme directed the work and made the judgment calls:
  what the letter may say, which data counts, what the advisor may change, which
  limits are accepted. Claude wrote the code, the prompts and the documents, ran
  the measurements and proposed options. Each change records who decided it.
- **[CLAUDE.md](CLAUDE.md)** is the agent's working memory, read at the start
  of every session. It holds the working rules (code in English, the key only in
  `.env`, the repository private), the decisions with their reasons, the facts
  checked in the data, and the status. It was in Portuguese, Guilherme's working
  language, until 20/12/2026; it is in English since.
- **[CHANGELOG.md](CHANGELOG.md)** records every change: what, why, who decided
  (Guilherme, or a rule already agreed), how it was checked, and what it did to
  Albert's letter. When research or reading led to a change, its entry cites it.
- **Measure, then decide.** No model, prompt or rule stayed because it looked
  right. Each LLM step ran several times on hand-made golden files or labeled
  letters (`scripts/eval_*.py`), and reading the failures turned into checks in
  code ([docs/pipeline.md](docs/pipeline.md)).
- **What the agent wrote is checked like the model's answers:** 247 tests,
  ruff, the checks of every step, and runs from a clean clone.
- **Local notes** (`notes/`, not in git) hold what is not part of the delivery,
  such as the review before sending and a study pack for the presentation.

## Status

| Step | Status |
|---|---|
| 1-6: statement, metrics, research view, profile rules, plan, letter | Done, measured and tested |
| 7: PDF (HTML template, SVG charts, Chromium, at most 2 pages) | Done and tested |
| Short report (2 pages) | Done: [docs/report.md](docs/report.md) |
| The case's three suggested improvements | Done: where the month's result came from (a chart per asset), Tesouro bonds named with the day's rate, the scenario never praising what the plan reduces, the letter's own font, and the email draft |
| For the advisor and for trust (17/12/2026) | Done: always two pages, no order language, a source for every number, the LLM judge, the advisor sheet and `advisor.yaml` |
| A second client (18/12/2026) | Done: Beatriz, made up, aggressive profile, a month with losses; six flaws found and fixed |
| Brave I's month (18/12/2026) | Done: a FIDC has no daily quota, so its month is the return in its CVM monthly report, 30/04 → 31/05 in place of 07/04 → 07/05 (Guilherme's decision; [docs/pipeline.md](docs/pipeline.md), step 2) |
| The plan's agent, rebuilt from market practice (18/12/2026) | Done: classes below their band first, no more than 60% of the month in one product, nothing bought in a class above the middle of its band, and what the month leaves for later goes to the advisor. Accepted plans went from 7 of 15 to 25 of 25 ([docs/pipeline.md](docs/pipeline.md), step 5) |
| Plain words and the judge (18-19/12/2026) | Done: a glossary of 14 terms checked in code (each term explained the first time the letter uses it), and the judge gives pass or fail with a critique, measured on labeled letters, some broken on purpose |
| A promise of returns (19/12/2026) | Done: caught in any wording ("sem risco", "retorno garantido", "vai render"), measured on 182 saved letters with no false alarm |
