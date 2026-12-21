# Engineering: AI practices, evaluation, code design and tests

Part of the [monthly investment letter, v2](../README.md). How the project is
built and checked: the AI engineering practices, how each LLM step was
measured, how the code is organized and tested, and how the work was done.
Each step in detail is in [pipeline.md](pipeline.md).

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

At list prices, a letter costs about US$ 0.06 with the judge (about 21
thousand tokens, Albert's delivered letter) when every step passes on the
first try, and up to about US$ 0.09 when steps need their one correction (31
thousand tokens for an earlier version of his letter, whose first draft left
"nota de crédito" unexplained). The research view adds US$ 0.03 a month,
shared by all clients. Rivet's own
cost field came out 1,000 times too small, so only tokens are logged. The
details, and what reading the answers taught the checks, are in
[docs/pipeline.md](pipeline.md).

**A second client** (18/12/2026). Beatriz is made up (real assets and prices):
aggressive profile, mostly stocks, and a month with losses, the opposite of
Albert's. Her letter ran with a new profile file and no change to the pipeline's
logic, and reading it found six flaws Albert's month could not show (a CDB
called a fund, an equity fund called multimarket, "most of the fall" for 36%, a
total given to the wrong thing). Each became a fix and a test; the list is in
[CHANGELOG.md](../CHANGELOG.md) and [docs/pipeline.md](pipeline.md).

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

## How this was built

Enter's email welcomed AI tools, and this project was built with one:
Guilherme worked with Claude Code, Anthropic's coding agent, from 14/12 to
21/12/2026, and every commit names it as co-author.

- **Who did what.** Guilherme directed the work and made the judgment calls:
  what the letter may say, which data counts, what the advisor may change, which
  limits are accepted. Claude wrote the code, the prompts and the documents, ran
  the measurements and proposed options. Each change records who decided it.
- **[CLAUDE.md](../CLAUDE.md)** is the agent's working memory, read at the start
  of every session. It holds the working rules (code in English, the key only in
  `.env`, the repository private), the decisions with their reasons, the facts
  checked in the data, and the status. It was in Portuguese, Guilherme's working
  language, until 20/12/2026; it is in English since.
- **[CHANGELOG.md](../CHANGELOG.md)** records every change: what, why, who decided
  (Guilherme, or a rule already agreed), how it was checked, and what it did to
  Albert's letter. When research or reading led to a change, its entry cites it.
- **Measure, then decide.** No model, prompt or rule stayed because it looked
  right. Each LLM step ran several times on hand-made golden files or labeled
  letters (`scripts/eval_*.py`), and reading the failures turned into checks in
  code ([docs/pipeline.md](pipeline.md)).
- **What the agent wrote is checked like the model's answers:** 247 tests,
  ruff, the checks of every step, and runs from a clean clone.
- **Local notes** (`notes/`, not in git) hold what is not part of the delivery,
  such as the review before sending and a study pack for the presentation.
