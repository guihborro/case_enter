# Enter case: monthly investment letter (XP middle market)

Project context for Claude. Summary checked against the case files on 14/12/2026.
Written in Portuguese until 20/12/2026, then translated to English (Guilherme's
decision): the file is in the repository, and the evaluators can read it.

## Working rules
- Code, comments, prompts and the Rivet graph: English. The client's letter: Brazilian
  Portuguese. Explanations to Guilherme: Brazilian Portuguese. This file: English.
- The OpenAI key lives only in `.env` (`OPENAI_API_KEY`). Never in code, in the
  `.rivet-project` or in git.
- The GitHub repository (guihborro/case_enter) has been **private** since 14/12/2026, and
  that is why the case files are versioned in `data/`. Never make it public with them
  (the XP report forbids redistribution). See `data/README.md`.
- Models the key allows (14/12/2026): gpt-4o, gpt-4o-mini, gpt-4.1, gpt-4.1-mini and the
  gpt-5.x family (e.g. gpt-5.4-mini, gpt-5.4-nano, gpt-5.5).
- Node.js 26 + `@ironclad/rivet-node` 1.25 installed; the v1 project loads with `loadProjectFromFile`.
- Guilherme must explain and defend everything on his own: simple, readable code,
  and the "why" of every decision written down.
- Delivery deadline: 21/12/2026. The case presentation is in January 2027.
- Everything is recorded (Guilherme's request, 17/12/2026): every change gets an entry in
  `CHANGELOG.md` (what, why, who decided, how it was checked, effect on Albert's letter),
  a commit and a push. The newest entry says "this commit"; the next commit puts in the hash.
  Analyses that are not code (e.g. other candidates' repositories) go in `notes/`,
  outside git, indexed in `notes/README.md`.

## The case
XP wants each advisor to serve 3x more clients with less than R$ 1 million. The monthly
letter explains: (1) how the portfolio did in the month, (2) how the scenario may affect it,
(3) how to consider adjusting it for the risk profile and the research.
"v1" is the MVP Enter delivered: `data/original/v1_enter_challenge.rivet-project`
and the letter `data/original/v1_output_letter.docx` ("Prezado João"). It is the "before".
Constraints: a letter of at most 2 pages, in Brazilian Portuguese, in letter format;
reference date 07/05/2025.

## Architecture
`python run.py --client albert --date 2025-05-07` → outputs in `output/<client>/<YYYY-MM>/`.
1. Statement → `portfolio.json`: the LLM extracts; code checks the sums, each line's
   consistency, and that each value is written in the statement. One correction; if it fails again, stop.
2. The month's numbers → `metrics.json`: code (stocks by the B3 close, funds by the CVM quota).
3. Research → `output/_monthly/<YYYY-MM>/macro_view.json`: LLM, once a month for all
   clients; a direction from a closed list per theme + a quote; code checks quotes and numbers.
4. Profile rules → `candidates.json`: code (`config/`).
5. Suggestions → `recommendations.json`: the LLM chooses among the candidates; code validates.
6. Letter → `letter.json`: the LLM writes; code checks every number.
7. PDF: HTML template → Chromium (Playwright); at most 2 pages (past that, a chart goes, never text).
8. Judge → `judge.json`: another LLM gives pass or fail on 4 criteria, with a critique; it neither changes nor blocks the letter.
9. Advisor sheet → `revisao.html`: code. The advisor decides in `advisor.yaml` and runs again.
Hybrid: Python does data, sums, rules, validation and the PDF. The LLM calls live
in Rivet graphs (English, with Graph Input/Output), called from Python through
`@ironclad/rivet-node`.

## Code structure (14/12/2026)
The case prescribes no code structure (only constraints and deliverables). Pattern adopted:
- One package per step in `src/`, always in the same shape: `*_schema.py` (the contract with
  the LLM), `*_checks.py` (pure functions: answer → list of `Check`), `<step>.py` (glue:
  prepares the inputs, `call_with_checks`, `save_step_result`).
- Shared: `src/llm` (Rivet, the step pattern, evaluations), `src/qa`, `src/market`,
  `src/paths.py`, `src/files.py`, `src/config.py`, `src/format_br.py`, `src/decisions.py`
  (the `advisor.yaml`: `run.py` reads it once and passes each step only its own part).
- Dependencies go one way: `run.py` → steps → shared. Steps do not call each other's
  logic; they exchange data through the JSON files in `output/` and share only schemas.
- A docstring and types on every function; `ruff check` and `ruff format` (settings in `pyproject.toml`).
- Documents (20/12/2026): the README is the overview (what it is, how to run, how it works,
  where each thing is); each step in detail in `docs/pipeline.md`; decisions, trade-offs and
  known limits in `docs/decisions.md`; AI practices, evaluation, code design, tests and how it
  was built in `docs/engineering.md`; history in `CHANGELOG.md`. New detail goes to docs/, not
  the README.

## Decisions
- One run = one client + one date = one letter.
- The month's window: 07/04/2025 → 07/05/2025 (a hypothesis: the case does not say which month).
- The case data is the letter's truth; anomalies become alerts for the advisor.
  Exception (17/12/2026, Guilherme's decision): the case's price file ("unfinished") matches
  no month, and for HAPV3 it mixes 2025 and 2024. Stocks now use the B3 close (Yahoo) in the
  window, applied to the statement value, as funds use the CVM quota. The file stays intact
  in `data/`, is only compared (alert `price_file_differs`, which the advisor confirms) and is
  no longer needed to run.
- Main benchmark: IPCA (the profile wants to preserve purchasing power); then the CDI;
  the Ibovespa only for the stock part.
- The profile becomes rules written once (YAML). The LLM does not reinterpret the profile.
- "Fell a lot" is not "sell": a fall raises a review alert.
- R1 with data: 10 years listed and dividends in 4 of the 5 years before the letter (Yahoo). MRFG3
  (3/5) and HAPV3 (7 years, 2/5) fall outside the profile → review, no sale.
- R2 on the national scale: on the global scale Brazil is BB, which would exclude the Tesouro
  bonds the profile itself names.
- Brave I (FIM CP) counts as fixed income and as credit. Bands, caps and the monthly limit are
  hypotheses marked in the YAML.
- The XP report is macro only and recommends no asset. The theme → class translation is ours,
  in config, open to review. The LLM only reads (6 themes, a direction from a closed list, a literal quote).
- Research: the last report published up to the letter's date. For 07/05/2025 it is the one of
  06/02/2025 (90 days before), the case's only one.
- A quote may skip the PDF's side column (loose lines of up to 3 words: names, titles,
  "Contato"), never words of the text. Without this, 3 faithful quotes were rejected.
- The letter suggests ("vale considerar"); the advisor does not manage the portfolio (item 6 of
  the XP report's legal notice).
- Suggestions: the LLM chooses the plan among the candidates; reductions in R$ and purchases in %
  of the month's budget. Code computes the budget (cash above its band + reductions, up to the
  monthly limit) and the amounts: given amounts in R$, gpt-4.1 got the sum wrong in 5 of 5.
- Every reduction code asks for goes into the plan (the LLM chooses how much, not whether). Purchases
  use the whole budget: cash above its band is idle money.
- A large bank's CDB does not count toward the private credit cap (bank credit within the FGC).
- Every LLM step follows `src/llm/checked_call.py`: call, check, one correction, stop.
- Letter: code builds the fact sheet (each number already in Brazilian format + the words that name it);
  the LLM only copies. Each number must be in a sentence with one of those words.
- The letter's LLM sees no name, account, statement or matured CDB (the advisor confirms first).
  A neutral greeting ("Olá, Albert,"): the statement does not give the gender. Alerts go to the advisor
  in `letter.json`, not into the letter.
- The published IPCA is another month's: never in the same sentence as a return of the month.
- The letter suggests, never orders: a check fails the imperative ("compre"), obligation
  ("você deve vender"), a first person who acts ("vamos aplicar") and urgency.
- A promise of returns in any wording (19/12/2026, Guilherme's decision: "Sim, amplie", yes, widen it):
  no risk or no loss, certainty, a sure/safe/guaranteed return, a return that "vai subir" said
  as a fact, a guarantee other than the FGC's. These pass: "deve subir", a market forecast ("a Selic
  vai subir"), "mais segura", "para garantir que..." and the legal notice. Before, it was a list of
  phrases, and "Os retornos são garantidos." passed.
- The letter never mentions a chart: a chart may be left out to fit in 2 pages.
- The letter compares assets only by the same measure, % with %, R$ with R$ (20/12/2026, a prompt
  rule). "Ganhos menores, de R$ 924,20 e R$ 1.090,51" next to funds in % was wrong in reais. The
  idle-cash fact says "rendendo o mesmo que o CDI", not "100% do CDI" (jargon the judge flagged).
- The month names the largest loss and its size (R$ or %): the judge did not catch a loss hidden
  or softened ("um leve recuo"), so it became a code check.
- Every number has a source (`Fact.source`, in Portuguese) in `letter.json` and on the advisor sheet;
  the LLM does not see the source.
- Judge: a pointer, not a gate. A criterion stays only if it catches a letter broken on purpose
  in words other than the rules' (honesty caught 0 of 4 and was dropped). Calibrate with blind
  labels from advisors before ordering a real queue.
- Judge pass/fail (18–19/12/2026, Guilherme's request: improve the judge from the research on best
  practices). The 1–5 score gave clarity 3 to almost every letter and did not say what to do. Now,
  per criterion: weakest passage → critique (problem and fix) → verdict. "Works but could be
  better" is a pass, with the improvement in the critique (a fail goes to the advisor, so it has
  to be a real problem). Measured on labeled letters (`scripts/eval_judge.py`; labels by Claude,
  provisional): gpt-4.1 fails 85% of what was broken and passes 100% of what is fine;
  gpt-5.4-mini, 88% and 83%. gpt-4.1 stays: every fail it gives is worth reading, temperature 0, no
  patch to Rivet (gpt-5.x needs the host us.api.openai.com and accepts neither temperature nor a
  token limit, which Rivet 1.25 sends for every model except o1/o3/o4).
- Glossary in code (18/12/2026, same request): `config/letter.yaml` has 14 terms with their
  explanation (a HYPOTHESIS of wording, to review with compliance). The first time the letter uses a term
  (also inside an asset's name), the same sentence carries the explanation, word for word; and
  an explanation in parentheses only next to its own term. Measured exceptions: words inside a
  quote do not count (the model put the explanation inside the quote, which must be literal);
  explaining again later is allowed (requiring "once only" failed 8 of 10 and the model did not fix it).
  Word limit 550 → 650 (the explanations add 60–90; 2 pages checked on the PDF).
  A term the judge finds unexplained goes into the glossary ("nota de crédito", 18/12/2026).
- `advisor.yaml` only narrows what the rules allow (remove, keep), never widens it; `note` only
  changes wording; free text never reaches the plan. An unknown id or name stops the run.
- The advisor's limit (17/12/2026, `advisor_limits` in step 4): the advisor chooses how the portfolio
  returns to the profile, not whether it does. A reduction that fixes a cap or a band (`*_above_limit`, Riza)
  stays; a reduction from the scenario (Brave: R2 not confirmed + unfavorable research) is judgment and
  may go (without the scenario, the rule would only ask for a review). A class below its band keeps one
  purchase (fixed income: C3/C4/C5; multimarket: C6, the only one). With money to invest, at least
  one purchase stays. A reduction goes only by `keep`, a purchase only by `remove`. Refused before the LLM.
- If the profile's rules leave nothing to buy, the reductions still go and the money stays in
  cash (the band check allows it). The advisor cannot cause this.
- Second client (18/12/2026, Guilherme's decision): "bem diferente" and "o contrário do Albert"
  (very different, Albert's opposite) → Beatriz, made up (name, account, profile text), with real
  assets and prices; an aggressive profile (`config/profiles/arrojado.yaml`, all hypotheses) and a
  month of losses. She is a test, not a deliverable.
- A month of losses: only the assets that lost get a share, and it is a share of the loss. The result's
  label is "Resultado ... (negativo é perda)", never "Ganho".
- Brave by the CVM monthly report (18/12/2026, Guilherme's decision: "se a gente não tem
  informação, vamos considerar o que a gente tem. Considera 31/5 como dia 7/5 e 30/4 como dia
  7/4", that is, use what we have, taking 31/05 as 07/05 and 30/04 as 07/04): a FIDC has no daily
  quota, so each day of the window moves to the end of its own month and the reported return of May
  goes in (30/04→31/05/2025, +1.29%). It uses the return, not the quota (2 decimals). On the letter's
  real date the May report did not exist (it comes out by mid-June): running on 07/05/2025 the CVM
  gives 404 and Brave goes back to having no return. The letter's footer, the number's source and
  the advisor sheet say so.
- With nothing the letter may name as "outside the month" (the matured CDB stays hidden), the
  month's paragraph does not mention what was left out (a check).
- The total invested in R$ is not a fact of the letter; the coverage (87.0%) is named only as
  "investido" (equity includes the cash). Each asset's class goes to the LLM ready-made, and
  a check fails "multimercado" in a sentence with a fund of another class.
- Advisor sheet: a sober form (black and gray, state in words). The ticked boxes
  become the text of `advisor.yaml` (a script in the page, no server); the advisor copies it,
  saves it and runs again.
- The suggestions agent from the research on best practices (18/12/2026, Guilherme's request; synthesis
  and sources in `notes/pesquisa_boas_praticas.md`). The prompt follows the GPT-4.1 guide (role,
  rules, numbered steps, a reminder after the data; no examples, which the model copies) and
  `analysis` is written before the choices. Studies show that LLMs concentrate on a few products and
  that the prompt barely changes this: the rules became checks in code. Code supplies the
  numbers the model got wrong (what can be reinvested in R$ 100 steps, the budget, `max_purchases`,
  each purchase's % range). Proposed by Claude and confirmed by Guilherme on 20/12/2026: at most
  60% of the month in one product if its class has another as good (`max_product_share_pct` in the
  profile's YAML; like the bands, the number is ours, not XP's); no purchase in a class above the
  middle of its band, counted after the reductions; the reductions use what the month allows to be
  reinvested. A class below its band comes first.
- What the month leaves for later (`limits_after_plan`): a cap still broken after the plan goes
  to the sheet (how much is left, about how many letters), and the letter says, with no number, that the
  reduction continues (a check).

## Facts checked in the data
- Equity R$ 386,858.82 = invested R$ 312,186.20 + balance R$ 74,672.62.
  Classes: stocks 60,311.79; funds 211,395.66; fixed income (CDB) 40,478.75. All match.
- Stocks in the month by the B3 (07/04→07/05/2025, Yahoo, checked on 17/12/2026): +17.34%,
  +R$ 8,913.57 (LREN3 12.12→14.37 +18.56%; MRFG3/MBRF3 18.55→20.57 +10.89%;
  ARZZ3/AZZA3 24.22→31.50 +30.06%; HAPV3 2.06→2.25 +9.22%). By the case CSV it was +3.30%
  (LREN3 +8.94%, MRFG3 −16.38%, ARZZ3 +0.05%, HAPV3 +76.44%). The Ibovespa fell 4.3% from 02/04
  to 07/04/2025 (the US tariff shock): part of the strong month is the rebound.
- The statement is, in practice, from April 2024: the 4 stocks' prices are the real closes
  of 05/04/2024 (LREN3 16.94; ARZZ3 56.58; HAPV3 3.97; MRFG3 10.26) and the funds' quota
  is from 04–05/04/2024.
- HAPV3 in the CSV mixes years: 2.25 = the real close of 07/05/2025 (in the column "Last month
  price"); 3.97 = 05/04/2024 (in the column "Current price"). Hence the +76.44%.
  Real month (07/04→07/05/2025): 2.06 → 2.25. The other stocks' "Last month price" column
  matches no close of Feb–Apr/2024 (MRFG3 never traded at 12.27 then). Yahoo
  adjusts prices for the reverse split (07/05/2025 shows as 33.75 = 2.25 × 15).
- The funds' "Rentabilidade" in the statement = value / amount invested − 1 (matches for all). It does not
  match the CVM quota over the same period (e.g. STK −14.51% in the statement, +10.21% by the quota),
  and Riza and Brave show an investment on 22/04/2021, before Riza's Advisory class had a quota.
  So the month's return comes from the quota, not from the statement.
- R1 checked outside Yahoo: Marfrig paid no dividends in 2012–2020, paid in 2021, 2022 and
  2024; Hapvida paid JCP until 2021 and nothing in 2022.
- CDB C6 IPCA+5.45% matured on 05/09/2024. ARZZ3 became AZZA3 (2024). On Yahoo, MRFG3's
  history is under MBRF3.SA. Hapvida did a 15:1 reverse split on 06/06/2025.
- Copom: Selic target 14.25% → 14.75% (decision on 07/05/2025, in force from 08/05). CDI from
  08/04 to 07/05/2025: +1.003%. Ibovespa 07/04→07/05/2025: +6.22%.
- Funds on the CVM (the Advisory class when the statement says Advisory): Riza 43.917.493/0001-31,
  Truxt 30.830.162/0001-18, STK 12.282.747/0001-69, Constellation 34.462.109/0001-62,
  Ibiuna 30.493.349/0001-73, Trend Investback 37.910.132/0001-60 (registered as TREND INB
  FIC RF Simples; found on 16/12/2026). Brave I = 35.726.300/0001-37, which became BRAVE 90
  FIC FIDC on 05/11/2024: a FIDC publishes no daily quota; its month comes from the monthly report (see
  Decisions). Month (CVM quotas): Riza +1.15%; Truxt +9.16%; STK +8.80%; Constellation +11.91%;
  Ibiuna +0.63%; Brave +1.29% (monthly report, 30/04→31/05). Assets with data (87.0% of invested),
  with stocks by the B3: +5.33%, a gain of R$ 13,745.50; LREN3 accounts for 31.7% of it and no
  asset lost. Before Brave: 63.8%, +6.88%, R$ 12,821.30, LREN3 34% (with the CSV it was
  +3.02% and HAPV3 accounted for 45.6%).
- Tesouro Direto on 07/05/2025 (Tesouro Transparente): IPCA+ 2029 at IPCA + 7.47%;
  IPCA+ 2035 at 7.34%; Selic 2029 and 2031.
- IPCA public on 07/05/2025: March, 0.56% in the month and 5.48% over 12 months (April came out on 09/05).
- Idle cash: 19.3% of equity; it missed ≈ R$ 749 at 100% of the CDI in the month.
- Macro report (06/02/2025): GDP 2.0% (2025); IPCA 6.1%; terminal Selic 15.50%;
  exchange rate 6.20; Fed with no cuts. Gross debt has two values in the report itself
  (table 80.3/83.9; text 79.9/83.6). A bearish view of commodity prices.
- v1 project (checked in the file on 18/12/2026): 4 gpt-4o-mini calls, temperature 0.5,
  a limit of 1,024 tokens; fixed paths from another computer; "Prezado João" in the prompt.
  The 3 summaries go into the wrong slots of the final prompt: the profile's into `macro_outlook`, the
  portfolio's into `risk_profile`, the scenario's into `portfolio_results`.
- Brave 90 in the CVM's FIDC monthly report (senior subclass, the only one with quotas):
  the month's return 1.08% (Mar/2025), 1.19% (Apr), 1.29% (May); CDI 0.96%, 1.06%, 1.14%.
  The quota is published with 2 decimals (1.76; 1.78; 1.80): only the reported return is usable. Deadline
  to file: 15 days after the month, so on 07/05/2025 April's might not have been published.
  Used in the letter since 18/12/2026: May's (see Decisions and `notes/brave_fidc.md`).

## Status
(Numbered by the plan's deliverables; the pipeline's steps are those in "Architecture".)
0. Setup: done.
1. Statement as a table: done (14/12/2026). gpt-4.1 chosen by measuring (10/10 accepted
   and equal to the golden file; the mini had 8/10). The cost Rivet reports is wrong
   (1000x smaller); we keep only tokens.
2. The month's numbers: done (14/12/2026). Funds by the CVM daily quota (CNPJ in
   `config/asset_master.csv`); only the IPCA already published on the letter's date.
3. Profile rules: done (14/12/2026). `config/profiles/moderado.yaml` + universe +
   research mapping; 4 lenses per asset produce `candidates.json`. With the research,
   Brave goes from "review" to "reduce": 14 candidates and 3 reviews.
   Quality review (14/12/2026): pipeline from scratch equal to the previous one; reading of
   old CVM files and a holiday at the turn of the month fixed.
4. Rivet graphs: `read_macro_view` done (14/12/2026). gpt-4.1: 5/5 accepted on the 1st try and equal
   to the golden file; the mini had 4/5 (it read "mantivemos as projeções" for the exchange rate as a stable
   real). ≈13 thousand tokens/month. The prompt says the direction is the expected one, not the past one
   (before that, gpt-4.1 marked commodities "stable" quoting the "visão baixista").
   Each step's cache now depends only on its own graph.
   `recommend` done (14/12/2026): gpt-4.1 5/5 accepted on the 1st try (4 identical plans); mini 0/5.
   Albert: reduce Riza and Brave by R$ 11 thousand each; R$ 77,300 in CDB 40%, IPCA+ 40%, Ibiuna 20%;
   cash 19.3% → 5.0%.
   `write_letter` done (14/12/2026): gpt-4.1 5/5 on the 1st try; the mini also 5/5, but in 4 of 5 it did not
   compare with the CDI and took twice as long. ≈6,700 tokens per letter.
5. Validator: done with the letter (`src/letter/letter_checks.py`, 19 checks, 24 on 18/12; the v1
   letter fails). The PDF has 3 more (at most 2 pages, nothing cut, no number without a check).
   Structure and quality (14/12/2026): cohesive packages, docstrings, ruff, new README and
   `docs/pipeline.md`; Albert's outputs identical before and after.
6. PDF: done (15/12/2026). `src/render/`: Jinja2 template + CSS, 2 SVG charts drawn in code
   (return × CDI/Ibovespa beside the month; allocation now → after, over the profile's band,
   below the table). Chart labels = values from the fact sheet. Chromium (Playwright)
   prints; pypdf reads it back and checks. Albert: 2 pages (the 2nd half full). 117 tests.
7. Short report: done (15/12/2026). `docs/report.md` (English, like the case brief) →
   `docs/report.pdf` by `scripts/build_report.py` (the letter's same Chromium; fails past
   2 pages). Covers: v1's problems, the approach and why, rollout and metrics, what I would do with
   a month. Still to do: package the delivery (letter PDF + report + repository link).
8. General check (15/12/2026): the case files equal those in the Drive (the same 10, the same
   sizes). In the Rivet app, Run uses each Graph Input's Default Value, and the project has
   none (Python passes the inputs). Each LLM step now saves its inputs in
   `graph_inputs/<graph>.json`, and `scripts/rivet_demo.py` writes in `output/` a copy of the project
   with them, which runs in the app (tested: the copy's letter passed the 19 checks). 119 tests.
   `.claude/settings.local.json` left git (local settings).
   Test from scratch in a clone, following the README: 119 tests and the full pipeline in ≈50 s (no cache).
   Statement, metrics and directions equal; the plan varied (CDB 50%, IPCA+ 30%, Ibiuna 20%, against
   40/40/20 in the cache) and passed everything. That run's letter said the high Selic benefits
   Riza and then suggested reducing it: the checks do not catch coherence between scenario and suggestions.
9. The case's 3 suggested improvements (16/12/2026):
   - Returns: "where the result came from" (gain in R$ and each asset's share,
     a blue/red bar chart in the letter); Trend found on the CVM; Brave explained.
   - Buying and selling: a concrete Tesouro bond, the one on sale on the date closest to the profile's horizon
     (`products.bond_horizon_years: 5`, a hypothesis) with the day's rate; only in the suggestion, the
     statement's portfolio does not change. The CDB stays generic (there is no public list of offers).
   - Formatting: an open font inside the page (DejaVu Sans, 9.5 pt; the PDF comes out the same on
     any computer); chart labels measured with the same font; "R$" never separates
     from the value; email `email.eml` with the PDF attached and no recipient (code, no LLM).
   - Coherence: the summary sets apart the assets the plan reduces, and a check fails a scenario
     that praises what the plan reduces (20 checks on the letter). 132 tests; report in 2 pages.
10. Advisor and trust (17/12/2026), with tight guardrails for gpt-4.1:
   - Always 2 pages: `fit_to_pages` drops charts in a fixed order (contributions, allocation,
     month); `render.json` → `left_out_to_fit`. Albert fits with all 3.
   - Letter: 23 checks (+ order language, + no mention of a chart, + the largest loss and its size).
     The prompt asks to explain each technical term the first time.
   - Each number's source: a table in `docs/pipeline.md`.
   - Judge (`src/judge/`, graph `judge_letter`): clarity, tone, no pressure, the why of each
     suggestion; the weakest passage sets the score and code checks it is in the letter. Measured
     (`scripts/eval_judge.py`): 4 of 4 broken letters caught, 12/12 accepted on the 1st try, ≈2 thousand
     tokens. On Albert's letter: clarity 3 (a term unexplained), the rest 5.
   - Advisor sheet (`src/advisor/`, `revisao.html`) + `advisor.yaml` (remove, keep,
     confirmed, note). Test: remove C3 → a new plan with Tesouro IPCA+ 2029, Selic 2031 and Ibiuna,
     still R$ 77,300; letter from 744 → 671 words; everything passed on the 1st try. 181 tests.
11. The advisor's limit and a new sheet (17/12/2026): `advisor_limits` (see Decisions); a test with
   keep Riza + remove C3-C5 stopped at step 4 with both reasons, no LLM. Sheet redesigned
   (a form with boxes, "obrigatória", an immediate refusal notice). Model checked: the 5
   graphs on gpt-4.1, temperature 0, `useModelInput: false`; spend recorded with all the
   measurements ≈ US$ 1.50; one letter ≈ 21 thousand tokens ≈ US$ 0.06. 189 tests.
12. Stocks by the B3 close (17/12/2026; see Decisions): the case CSV becomes a check.
   Candidates unchanged; MRFG3 no longer falls (the R5 reason goes, it stays under review by R1).
   The plan was generated again (CDB 40%, IPCA+ 30%, Ibiuna 30%; still R$ 77,300) and so was the letter:
   23 checks, 2 pages; judge: clarity 3 ("multimercados" unexplained).
   Sheet: 5 points to confirm (+ price file × B3, + ARZZ3 +30.1%). 191 tests.
13. Record and checks (18/12/2026): `CHANGELOG.md` with the whole history; a test that locks
   the 5 graphs on gpt-4.1, temperature 0, no swap at run time (`tests/test_rivet.py`); v1's
   crossed summaries went into the report (still 2 pages). Albert's letter unchanged. 193 tests.
14. Second client (18/12/2026): Beatriz, aggressive, a month of losses (−5.94%; stocks −7.82% against
   the Ibovespa's +6.22%; PETR4 36.4% of the loss). Ran from start to end without changing the logic (a new profile
   = a new YAML + lines in `asset_master.csv`). Reading the letters found 6 flaws that Albert's month
   did not show (FIF in the name; a CDB called a fund; "a maior parte da queda" for 36%; an equity fund
   called multimarket; "R$ 312.186,20 do patrimônio" in Albert's letter; "Ganho" for a
   negative number); all fixed and tested. Letter: 24 checks (Beatriz 721 words,
   Albert 761), 2 pages; judge average 4.5 on both. Albert's plan unchanged. 199 tests.
   Still unfixed: "multimercado" unexplained (clarity 3 from the judge). Fixed in item 17.
15. Brave by the CVM monthly report (18/12/2026, see Decisions): Albert covers 87.0% of invested
   (+5.33%, R$ 13,745.50). In the check: the false sentence "não houve ativos sem retorno" (a new
   check, 25 in all), the footer's dates became facts, a doubled sign with a plural or a comma
   ("caíram -2,48%", "perda, de -R$") is now caught, the labels of the returns of "todos os
   fundos" and "só as ações" became explicit. Plan unchanged; 761 words; 2 pages. 206 tests.
16. The suggestions agent from the research (18/12/2026, see Decisions). Measured in 5 situations
   (`scripts/eval_recommend.py`, `--scenarios`): 1st try 4/15 → 23/25; accepted 7/15 → 25/25.
   The measurement found: our check read "2035" and "WEGE3" as numbers; 6 moves; 79% in one
   bond; a reduction smaller than allowed; R$ 9,042. Albert: reduce Brave 12,000 and Riza 10,000;
   R$ 77,300 in CDB 48%, IPCA+ 2029 32%, Ibiuna 20%; after the plan, private credit still
   stands at 37.93% (≈1 more letter). Letter: 26 checks, 799 words, 2 pages; judge 4.5
   (clarity 3). Beatriz: reduce PETR4 19,000; CDB 48%, IPCA+ 2035 32%, WEGE3 20%. 216 tests.
   Next: the glossary in code (clarity 3) and the measured pass/fail judge (item 17).
17. Glossary and pass/fail judge (18–19/12/2026, see Decisions). Letters, gpt-4.1, 10 per
   client: Albert 1st try 7/10 → 7/10, accepted 9/10 → 10/10, 556 → 601 words; Beatriz
   0/10 → 9/10, 10/10 → 9/10, 517 → 575. The measurement found 5 old flaws in the checks
   ("Riza" inside "desvalorizar"; a sentence cut at "S.A. ("; "desfavorável" read as praise;
   coherence now by clause; "multimercado" goes with the nearest fund). Letter: 28
   checks; Albert 783 words, Beatriz 818 (with the table and the footer), 2 pages; the judge passes
   all 4 criteria on both. Plan unchanged. 229 tests; report in 2 pages.
   Found by gpt-5.4-mini: Beatriz's letter quotes literally a sentence full of jargon
   ("Selic terminal", "p.p.", "política monetária"); the quote must be literal and its words
   do not go through the glossary check.
   Accepted limit (19/12/2026, Guilherme's decision: "deixa assim", leave it): the case neither requires nor forbids
   quotes; it only asks, in its context, for market trends "in lay terms". v1 did not quote, but
   left every term unexplained (benchmark, PIB, volatilidade...). The sentence before the
   quote already says the same in plain words. Documented in `docs/pipeline.md` (step 6).
18. Promise check widened (19/12/2026, see Decisions). Found while preparing the study
   pack (`notes/estudo/`): "Os retornos são garantidos." and the promise used to measure the judge
   passed the 28 checks. Now 5 ways to promise, sentence by sentence. Measured on the 182
   saved letters: none flagged (the 1st draft flagged 30 for "para garantir que as ações
   estejam alinhadas"). Albert and Beatriz unchanged, still 28 checks. 247 tests.
19. Review before delivery (20/12/2026; `notes/revisao_final.md`): the case brief, the Enter emails and
   the other candidates' repositories checked again (no new pushes since 16/12). The README brought up to
   date (status to 19/12, v1 described as four calls, setup for macOS and Linux). The three plan rules
   proposed by Claude confirmed by Guilherme. This file translated to English. The small public
   data files (Banco Central, Tesouro, Yahoo; 88 KB) went into git, and a clean clone ran both
   clients offline with identical results. README sections "Key decisions and trade-offs" and
   "Known limits", then "How this was built", then the README split in three (README, docs/decisions.md,
   docs/engineering.md; see Code structure); the short report says Brave's month comes from a report published after the
   letter's date (still 2 pages). Packaging done: `deliverables/` (the letters, the advisor sheet as
   PDF), the sample letters' LLM answers versioned (a clone needs no key), a deliverables table atop
   the README. Test from scratch done: a GitHub clone installed by the README gave identical letters
   without a key, and with `--refresh` passed everything with the plan's CDB/IPCA+ shares swapped;
   Windows `activate` needed `Set-ExecutionPolicy -Scope Process` (added). Final review: docstrings,
   both letters written again (compare like with like; no "100% do CDI"): Albert 826 words, Beatriz
   786, 1st try, judge 4/4, plan unchanged. Still open: sending the email (delivery order: 5 → 8 → 7 → 1 → 2 → email to Clara, replying to her 14/12 email
   with the two PDFs, the repository as a zip, and the private GitHub link).
