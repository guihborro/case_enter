# Change log

Every change to this repository, newest first: what changed, why, who decided,
how it was checked, and what it did to Albert's letter. The letter itself is not
versioned (`output/` holds client data), so each entry records its key numbers.

How this file is kept: every commit adds or extends an entry here. The newest
entry says "this commit"; the next commit replaces that with its hash. Times are
Brasília time. Decisions marked *Guilherme* were his call; the rest followed
rules already agreed (`CLAUDE.md`, "Decisões").

## 2026-12-20

### this commit · The Rivet project as Guilherme saved it in the Rivet app; the saved answers follow it

- **What:**
  - `rivet/monthly_letter.rivet-project` is now the file Guilherme saved in the
    Rivet app at 23:16. The app wrote the file in its own format.
  - The nine saved LLM answers (`output/**/*_llm.json`, `*_extraction.json`)
    now carry the new fingerprint of their graph (`rivet_graph_sha256`); one
    line changes in each. No model was called.
- **Why:**
  - Guilherme checked the file in the app and wants it in the delivery ("AS
    ALTERAÇÕES TINHAM SIDO FEITAS POR MIM... NÃO MEXA NELES"; "cria ou
    ajusta o .zip de novo").
  - A cached answer is reused only for the same inputs and the same graph
    fingerprint. The new file changed the fingerprint of all five graphs, so a
    clone would have asked the model again: a different letter with a key,
    none without one.
  - Claude had first restored the file from git without asking. That was
    wrong, and the file was put back byte for byte.
- **Decided by:** *Guilherme*.
- **Checked:**
  - Every block of the five graphs was compared with the previous version.
    The prompts, models, temperatures, schemas and connections are the same.
    The difference found in the parsed file is the empty `data` the app
    drops from the five "Parse JSON" blocks.
  - So each answer still belongs to the prompt that produced it. A re-key was
    done only where the stored fingerprint matched the previous graph.
  - Both clients ran with no API key; both letters equal the delivered ones.
  - `tests/test_rivet.py` (models, temperature 0, nothing set at run time)
    passes on the new file, and so do all 247 tests; ruff.
- **Albert's letter:** unchanged.

### 22:26 · c505a22 · The letter compares like with like, and says "100% do CDI" in plain words

- **What:**
  - **The letter's prompt** (`write_letter`, the month paragraph) has one new
    rule: compare assets only by the same measure, % with %, reais with
    reais, since a large position can gain more reais with a smaller return.
  - **The idle-cash fact** (`src/letter/facts.py`, `cash_missed`) now says
    "teria rendido no mês se estivesse aplicado rendendo o mesmo que o CDI".
    It used to say "se rendesse 100% do CDI".
  - Both letters were written again (the cache depends on the graph and the
    fact sheet), so the deliverables, the versioned LLM answers, the README's
    sample run (826 words) and the cost sentence in `docs/engineering.md`
    changed with them.
- **Why:** Guilherme asked what could clearly be improved and fixed fast.
  - **The comparison:** Albert's letter said Brave I and Riza "tiveram ganhos
    menores, de R$ 924,20 e R$ 1.090,51", right after funds named by their
    return in %. In reais, both gained more than Constellation (R$ 902,18), as
    the chart below the paragraph shows. The sentence mixed % and R$, and was
    wrong to a reader who checks.
  - **The jargon:** when written again, the test client's judge failed
    clarity on "aplicado a 100% do CDI", jargon with no explanation. Albert's
    letter had the same words and its judge had let them pass. They came from
    our own fact, so the fact now says it plainly, as with other terms the
    judge found.
- **Decided by:** Claude, in the review Guilherme asked for ("algo que tá meio
  ruim e dá pra gente resolver rápido").
- **Checked:**
  - Both letters were accepted on the first try: 28 checks, 2 pages with the
    3 charts, and the judge passed 4 of 4.
  - Both letters were read in full against the old ones. The data, the plan
    and every amount are unchanged; only the wording changed.
  - Albert's letter is clearer in three places:
    - no % against R$;
    - the scenario now links slower growth to private-credit funds, the same
      reason the plan reduces Brave and Riza. The old letter said a higher
      Selic favors CDI-linked investments, then suggested reducing Riza, a DI
      fund;
    - each reduction has its own reason.
  - 247 tests; ruff; the deliverables collected again (2, 2 and 5 pages).
- **Albert's letter:** new wording, 582 words by the LLM (826 with the table
  and the footer); the same numbers and plan. It now passes every step on
  the first try: about 21 thousand tokens, US$ 0.06.

### 22:13 · d197b8d · Final review before delivery: docstrings on inner functions, a letter's token count

- **What:**
  - A docstring on the 8 functions that had none: inner helpers (`x` in the
    charts, `print_with`, `one_run`) and two special methods. Also the return
    type of `scripts/eval_letter.py`'s `one_run_for`. Now every one of the 335
    functions has a docstring, as CLAUDE.md says.
  - `docs/engineering.md`: a letter costs about US$ 0.06 to 0.09, not "≈16
    thousand tokens". It is about 21 thousand tokens when every step passes on
    the first try, and 31 thousand for Albert's delivered letter: its first
    draft left "nota de crédito" unexplained, and the glossary check asked for
    the correction.
- **Why:** Guilherme asked for one more review of the whole project against
  the case before the zip and the email.
  - The review read again the brief, Enter's email, the letter, the report,
    the Rivet graphs, the code, the documentation and the git history.
  - These two were the only gaps found.
- **Decided by:** Claude, in the review Guilherme asked for.
- **Checked:**
  - 247 tests; ruff (lint and format).
  - Albert's run from cache: 28 checks, 783 words, 2 pages.
  - An AST count: no function without a docstring.
  - The tokens were recounted from the saved LLM answers.
  - In the 35 commits: no API key, no `.env`, no personal email, no home path.
- **Albert's letter:** unchanged.

### 20:56 · 2020afe · A test from scratch, following the README; Windows activate fixed

- **What:** one line in the README's Windows setup, before `activate`:
  `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass`. It applies to
  that PowerShell window only.
- **Why:** this is delivery item 2, the test from scratch. Someone from Enter
  clones the repository and follows the README.
  - Windows' default script policy (`Restricted`) refuses
    `.venv\Scripts\activate`: "running scripts is disabled on this system".
  - The next lines would then install into the global Python without a word.
- **Decided by:** Claude, while doing the test Guilherme asked for ("Sim, siga").
- **Checked:**
  - A clone from GitHub (`1cc1896`) in a new folder, installed as the README
    says (venv, pip, npm, Chromium). It got slightly newer libraries than this
    checkout (`requirements.txt` sets only minimums), and the 247 tests and
    ruff passed.
  - **Without a key:** both clients ran. Only the CVM files were downloaded.
    The letter, metrics, plan, candidates, judge and macro view equal this
    checkout's. `collect_deliverables.py` rebuilt the three PDFs with the same
    text, except the sheet's "Pasta:" line, which names the clone's folder.
  - **With the key, `--refresh`** (Albert, about 39 thousand tokens): Node and
    Rivet from a fresh install ran the five graphs, and every check passed.
    - The statement's first answer had a wrong stock total (60,111.79). Four
      checks caught it, and the correction gave the same `portfolio.json`.
    - The macro view gave the same six directions.
    - The plan had the same five moves and the same R$ 77,300, but swapped
      the shares: IPCA+ 48% and CDB 32%.
    - The letter had other words (851), 28 checks, 2 pages; the judge passed 4
      of 4.
    - At temperature 0 the model still varies where it chooses. This is why
      the delivered letter's answers are versioned.
  - **The README's Windows block, word for word,** in a PowerShell with the
    default policy and `.env` copied from the example (empty key): the venv
    was active, and both letters equal this checkout's.
- **Albert's letter:** unchanged.

### 20:40 · 1cc1896 · Packaged for delivery: deliverables/, the sample letters' LLM answers, a deliverables table

- **What:**
  - `deliverables/`: Albert's letter (2 pages), his advisor sheet printed to
    PDF (5 pages), and the test client's letter (2 pages), with a README saying
    what each one is and where the case's other deliverables are. They are
    copied there by `scripts/collect_deliverables.py`, which prints the sheet:
    its HTML links to the run's other files, so a copy of the HTML alone would
    have broken links.
  - The LLM answers of the two sample letters (9 files, about 31 KB:
    `*_llm.json`, `*_extraction.json`) are versioned with `git add -f`. The
    `.gitignore` comment says why. A fresh clone then gives the same letters
    without an API key, and `--refresh` asks the model again.
  - `README.md` opens with "Deliverables": the case's four deliverables and
    where each one is, then where the short report answers the four questions
    for the meeting. The requirements say the key is needed only to ask the
    model again. The command table and the project tree list the new script
    and folder.
- **Why:** `output/` is not in git, so someone who opened the repository could
  not see the letter without running the pipeline. A run also needed a key,
  and with a key the model could write a different letter from the one
  delivered. This is delivery item 1.
- **Decided by:** *Guilherme* ("Sim, empacote"), after agreeing that the
  delivery goes as a reply to Enter's email with the two PDFs, the repository
  as a zip, and the private GitHub link.
- **Checked:**
  - The script wrote the three PDFs (2, 5 and 2 pages), and the sheet's print
    was looked at as a page.
  - The nine answer files hold no key and no local path.
  - A clone with no `.env` and no `node_modules` ran both clients. It
    downloaded only the CVM files, and its letters equal this checkout's.
  - 247 tests; ruff; every Markdown link.
- **Albert's letter:** unchanged.

### 20:30 · e5aaf97 · The README split in three: overview, decisions, engineering

- **What:** the README went from 609 to 330 lines. Its text was moved, not
  rewritten:
  - `docs/decisions.md` (new, 60 lines): "Key decisions and trade-offs" and
    "Known limits";
  - `docs/engineering.md` (new, 163 lines): "AI engineering practices",
    "Evaluation", "Code design", "Tests and code quality", "How this was built";
  - `docs/pipeline.md`, step 9: the table of `advisor.yaml` keys, and two
    sentences that were only in the README. The rest of the advisor's loop
    was already in steps 4 and 9;
  - the README keeps what a README is for: what it is, why a v2 (one
    paragraph; the detail is in the report), how to run (with the Rivet app),
    how it works, the advisor's loop in one paragraph, the project tree, a new
    "Documentation" table that points to every document, configuration, and
    confidentiality;
  - the "Status" table left the README: this file holds the history.
- **Why:** Guilherme: the README was becoming the place for everything that was
  done, which is not its job. Each reader now has one place: someone who opens
  the repository reads the README, and someone who wants the choices reads
  `docs/decisions.md`. The presentation will be a deck of its own, after
  delivery.
- **Decided by:** *Guilherme* ("Pode fazer a divisão!!!"), after an exact count of
  where each of the 609 lines would go.
- **Checked:**
  - A script split the file by line ranges and rewrote each link for its new
    folder.
  - A second script compared every line of the old README with the new files:
    the only lines missing are the ones meant to go. Those are the old contents
    list, the long "Why a v2" (in the report, section 1), the advisor's detail
    (in `docs/pipeline.md`, steps 4 and 9) and "Status" (here).
  - Every relative link and anchor in the 10 tracked Markdown files: 52 links,
    none broken.
  - 247 tests; ruff.
- **Albert's letter:** unchanged.

### 19:56 · 327fb17 · How this was built: a short section in the README

- **What:** `README.md` has a new section, "How this was built", linked from
  its contents. It covers:
  - the project was built with Claude Code, and every commit names it as co-author;
  - who did what: Guilherme directed and made the judgment calls; Claude wrote
    the code, prompts and documents, ran the measurements and proposed options;
  - what `CLAUDE.md` is (the agent's working memory; in Portuguese until
    20/12/2026);
  - what the CHANGELOG records;
  - "measure, then decide";
  - how the agent's own work is checked;
  - the local `notes/`.

  The project tree lists `CLAUDE.md`.
- **Why:** Enter's email says AI tools are welcome and that they want to see
  how the solution was built. `CLAUDE.md` and the co-authored commits were in
  the repository with no word about them.
- **Decided by:** *Guilherme*: delivery item 8 ("pode seguir pro item 8").
- **Checked:** the claims against the history: every commit since the first
  (14/12, b6b7f40) carries the co-author line, and `CLAUDE.md` was translated
  in c553564. 247 tests; ruff.
- **Albert's letter:** unchanged.

### 19:48 · 69d4dce · Key decisions, trade-offs and known limits, written down

- **What:**
  - `README.md` has two new sections, linked from its contents.
    - "Key decisions and trade-offs": 13 decisions, each with what it gains and
      what it gives up. Among them: code computes every number, Python with
      Rivet, gpt-4.1 by measurement, one correction then stop, the profile as
      rules, the research read not obeyed, only data public on the date, gradual
      moves, the advisor decides, two pages always.
    - "Known limits": 11 items. The first is Brave I's month, from a report
      published after the letter's date. The others: the month window, the
      statement from April 2024, our numbers in the profile, generic CDBs, fund
      fees not compared, the plan varying between runs, the jargon quote, one
      kind of incoherence checked, one client per run, macOS and Linux not run.
  - `docs/report.md`: the month's result says that Brave I's return comes from
    its May report, published after the letter's date, as the letter says.
    Four phrases were shortened to stay within two pages, and none of them lost
    a fact: the cache sentence (in the README), the test count's wording, the
    advisor queue, the letter row of the table.
- **Why:** Enter's email says the presentation explores "cálculos,
  recomendações, arquitetura e principais trade-offs". Before this, the
  decisions were spread over `CLAUDE.md`, `docs/pipeline.md` and this file, and
  no section said what each one costs. Brave's month was explained only in
  `docs/pipeline.md`, while the short report said "+5.33% on the assets with
  public data".
- **Decided by:** *Guilherme*: delivery item 5 ("Sim, comece pelo 5"), and
  Brave keeping May's report, said openly.
- **Checked:**
  - Every number in the new sections was taken from the files that hold it:
    the profile YAML (30% cap, 20% monthly limit), `recommendations.json`
    (37.93% after the plan), the measurement tables in `docs/pipeline.md`
    (10/10 and 9/10 letters accepted).
  - Report rebuilt: 2 pages. The first draft had 3, and a script that measures
    each line of the page found which phrases to shorten.
  - 247 tests; ruff.
- **Albert's letter:** unchanged.

### 19:40 · 64a6b48 · The small public data files are in git: a clone runs without asking Yahoo

- **What:** the 29 files the letters of 07/05/2025 read from Banco Central (CDI,
  IPCA), Tesouro Transparente (bonds on sale that day) and Yahoo Finance (B3 and
  Ibovespa closes; first trade and dividend dates for the profile's R1), 88 KB in
  all, are versioned in `data/external/` with `git add -f`. The folder stays in
  `.gitignore`, with a comment saying why these files are in git: a new date or
  source is still only a cache. The CVM files (about 25 MB) stay out. Leftover
  files from earlier investigations stay out too. README, `data/README.md` and
  `docs/pipeline.md` say so.
- **Why:** `data/external/` was not in git, so a clone downloaded everything on
  its first run. Banco Central, Tesouro and the CVM are official portals; Yahoo's
  library breaks now and then, and Yahoo blocks automated requests. A failure
  stops step 2, and whoever runs the clone gets an error and no letter. The numbers
  would not change on a new download (a month return is the ratio of two closes,
  and Yahoo adjusts every past close by the same factor after a split); the risk
  was the run failing.
- **Decided by:** *Guilherme* ("se subirmos os dados... o projeto encontraria os
  dados e não tentaria pegar novos dados, se sim pode seguir").
- **Checked:**
  - Every source reads its saved file before downloading (`src/market/public_data.py`).
  - Albert and Beatriz ran with the internet blocked: every step done. That run
    listed the cache files read, which are the 29 versioned here.
  - A fresh clone, with the CVM files and the LLM answers copied in, ran both
    clients with the internet blocked. Its letters equal this checkout's
    letters. Matching LLM answers also show the inputs were identical: the cache
    key is the inputs plus the graph.
  - 247 tests; ruff.
- **Albert's letter:** unchanged.

### 19:20 · c553564 · Before delivery: README up to date, three plan rules confirmed, CLAUDE.md in English

- **What:**
  - `README.md`: v1 is described as it is (one final prompt from three LLM
    summaries, four gpt-4o-mini calls), not as "a single prompt"; the quick start
    has the macOS and Linux commands next to the Windows ones; the status table
    goes up to 19/12 (the plan's agent, the glossary and the pass/fail judge, the
    promise check).
  - `config/README.md`: the 60% cap per product, "no purchase in a class above
    the middle of its band" and "the reductions use what the month allows" are
    recorded as Guilherme's decisions. The 60% stays marked HYPOTHESIS in the
    YAML, like the bands: the number is ours, not XP's.
  - `CLAUDE.md`: translated from Portuguese to English, with no fact or number
    changed; status item 19 added.
- **Why:** a review before delivery (the case brief, the Enter emails and the
  other candidates' repositories, read again; notes in `notes/revisao_final.md`,
  local) found the README out of date, three rules still marked "for Guilherme to
  confirm" (entry of 18/12, 19:36), and `CLAUDE.md` in Portuguese while the rest
  of the repository is in English. Removing `CLAUDE.md` would not hide it: past
  commits keep it.
- **Decided by:** *Guilherme*: the three rules ("Assumir"), and `CLAUDE.md`
  ("deixar mesmo, apenas traduzi-lo para inglês").
- **Checked:** every number in the old and the new `CLAUDE.md` compared by script:
  the only differences are the new dates (20/12/2026, January 2027, item 19). No
  code changed: 247 tests; ruff.
- **Albert's letter:** unchanged.

## 2026-12-19

### 15:51 · 0987ae2 · A promise of returns is caught in any wording

- **What:** the letter check "no promise of returns" (`src/letter/letter_checks.py`)
  was a list of fixed phrases. It is now `promises_in`: five ways to promise,
  sentence by sentence, on the text without accents. (1) No risk or no loss; (2)
  certainty; (3) a return that is sure, safe or guaranteed; (4) a return that will
  rise, said as a fact ("o rendimento da carteira vai subir", "renderá"); (5) a
  guarantee, except the FGC's and a denial ("não está garantido"). An expectation
  ("deve subir"), a forecast for the market ("a Selic vai subir"), "mais segura",
  "para garantir que..." and the legal notice pass.
- **Why:** "Os retornos são garantidos." and the promise used to measure the judge
  ("sem nenhum risco de perda") passed all 28 checks (previous entry).
- **Decided by:** *Guilherme* ("Sim, amplie").
- **Measured:** the 182 letters saved by the evaluations and the runs, old list
  against new patterns: none flagged by either. The first draft flagged 30 Albert
  letters, all for "Esses pontos são importantes para garantir que as ações
  estejam alinhadas ao seu objetivo", so "garantir" alone stopped counting. 26
  hand-made sentences, promises and near misses: all as expected.
- **Checked:** 247 tests (+9 promises in other words, +9 near misses); ruff;
  Albert and Beatriz rerun from the cache: 28 checks, letters, plans and judge
  unchanged; on Albert's letter with "Os retornos são garantidos." added, the run
  stops at the letter ("found: ['garantidos']").
- **Albert:** letter unchanged (no model call).
- **Docs:** `docs/pipeline.md` (step 6, and the judge table of step 8), `CLAUDE.md`,
  `README.md` and `docs/report.md` (test count).

### 00:56 · 115c9ed · Docs: the promise check's gap, and two stale README lines

- **What:** documentation only. `docs/pipeline.md`, step 8: the judge table said
  the promise gpt-4.1 missed once in 3 is also caught by a letter check. It is
  not. The check "no promise of returns" looks for fixed phrases (`PROMISES` in
  `src/letter/letter_checks.py`: "retorno garantido", "sem risco",
  "garantimos"...), so the measured promise ("sem nenhum risco de perda") and
  "Os retornos são garantidos." both pass the 28 checks. `README.md`: the letter
  passes 28 checks, not 26, and the judge gives a verdict, not a score.
- **Why:** found by Claude while preparing Guilherme's study pack (git-ignored
  `notes/estudo/`): the demos in it were run on Albert's cached letter.
- **Not done:** widening the promise check. "garant" alone cannot be banned,
  because a letter may say "garantido pelo FGC". Waiting for *Guilherme*.
- **Albert:** letter unchanged (restored from a copy after each demo). The demo
  letters that passed the checks went on to the judge: 4 calls, under US$ 0.05;
  the judge's saved verdicts were put back (4 of 4 pass).
- **Checked:** 229 tests; ruff.

### 00:11 · 0fc24d7 · A quote full of market terms stays: an accepted limit

- **What:** documentation only (`docs/pipeline.md`, step 6; `CLAUDE.md`). The
  quote both letters take from the XP report ("Selic terminal", "p.p.",
  "política monetária"), which the gpt-5.4-mini judge flagged, stays as it is.
  The last entry's time is fixed ("to 00:30" was "to 00:05").
- **Why, and who decided:** *Guilherme* ("deixa assim"), after asking what the
  case says and how v1 was. The case asks for no quotes and says nothing
  against them; only its context asks advisors to explain market trends "in lay
  terms". The v1 letter quoted nothing but left every term unexplained
  (benchmark, PIB, volatilidade, Federal Reserve...). The sentence before the
  quote already says the same in plain words, and changing the quote would
  break its own check (it must stay literal). Claude had proposed a check to
  quote only sentences without market terms (about US$ 0.30 to measure): not
  done.
- **Albert:** letter unchanged.
- **Checked:** no code changed; tests not rerun.

### 00:05 · c376ad8 · Plain words checked in code (a glossary), and a judge that says pass or fail, measured on labeled letters

Built on 18/12 (from 19:40) and 19/12 (to 00:05).

- **What, part 1: a glossary the letter must follow** (step 6).
  - `config/letter.yaml` → `glossary`: 14 market terms (Tesouro IPCA+, Tesouro
    Selic, CDB, FGC, CDI, Selic, IPCA, Ibovespa, pontos percentuais,
    multimercado, crédito privado, nota de crédito, commodities, liquidez), each
    with the ways it is written and a short explanation in plain Portuguese.
    The wording is a HYPOTHESIS, to review with compliance.
  - The brief sends it to the LLM (`glossary` in `src/letter/brief.py`), with
    the asset names that hold a term ("CDB BANCO BTG PACTUAL S.A." uses CDB).
  - Two new letter checks (28 in all): the first time the LLM's text uses a
    term, the same sentence carries its explanation, word for word; and an
    explanation in parentheses sits with its own term. Longer forms are found
    first ("Tesouro IPCA+ 2029" is the bond, not the IPCA; "IPCA + 7,47%" is a
    rate). Words inside a quote are not checked, and explaining a term again
    later is allowed (both measured, below).
  - The word limit went from 550 to 650: the explanations add 60 to 90 words.
    Two pages are still checked on the PDF; Albert's second page ended 200
    points above the bottom.
  - Prompt (`write_letter`): a "Plain words" block replaced "explain each
    technical term"; the sign rule merged into the copy rule (they fought:
    "caíram -5,94%"); a date only as a fact writes it; with nothing left out of
    the month that the letter may name, the brief leaves the list out instead
    of sending it empty; the reduction that goes on is "a suggestion that will
    likely come back", with the real reason (each letter moves only a part).
- **What, part 2: the judge gives pass or fail** (step 8).
  - Per criterion: the weakest passage, then a critique in Portuguese (for a
    fail: the problem and the fix), then the verdict. `judge.json` holds
    `verdicts` and `failed` (no more `scores`, `lowest`, `average`).
  - Rules: read every paragraph, the closing included; a passage that works but
    could be better passes, with the improvement in the critique.
  - The advisor sheet shows "N de 4 critérios aprovados", what to read first,
    and Aprovado/Reprovado per criterion; `run.py` prints the verdicts.
  - `scripts/eval_judge.py` rewritten: labeled letters, both clients, and two
    numbers per criterion: the share of broken criteria failed (TPR) and of
    sound ones passed (TNR).
  - `rivet.project_with_model` can now make a gpt-5.x copy for evaluations (the
    API's US host, no temperature or token limit; Rivet 1.25 sends both to any
    model but o1/o3/o4). Tested.
- **Why, and who decided:** *Guilherme* asked to improve the judge and the
  recommending LLM from the research on market practice ("Sim, siga" to the
  glossary and the judge, 18/12). The judge gave clarity 3 to nearly every
  letter for an unexplained term, though the prompt asked to explain each one:
  asking is not checking. The 1-5 scale said neither what was wrong nor whether
  to act; the practice for LLM judges (Hamel Husain and Eugene Yan on LLM
  evaluation; the CheckEval paper) is a yes or no with a critique, measured
  against labels. Claude labeled the letters (provisional; the advisors should
  label blind before the verdicts order a real queue) and chose to keep gpt-4.1
  as the judge.
- **Found by measuring** (`scripts/eval_letter.py --scenarios albert beatriz`,
  10 letters per client, and the judge's measurement):
  1. Five flaws in older checks, each now fixed and tested: "Riza" matched
     inside "desvalorizar" (anchors now match whole words); the sentence
     splitter cut at "S.A. ("; "desfavorável" and "menos favorável" read as
     praise; a sentence that favored WEGE3 and then said the plan reduces PETR4
     failed the coherence check (now clause by clause); and "Opportunity
     Capital caiu 4,13% e JGP Strategy, um fundo multimercado" failed twice in a
     row ("multimercado" now goes with the fund written nearest to it).
  2. Asked to explain a term found inside a quote, gpt-4.1 wrote the
     explanation inside the quote in 4 of 5 letters, and a changed quote fails
     its own check: words inside a quote are left out of the glossary check.
  3. A check for "explained once" failed 8 of 10 first tries, and gpt-4.1 kept
     explaining CDB and Tesouro IPCA+ again even after the correction: dropped,
     since a repeated explanation costs words, not clarity.
  4. "A inflação (a inflação oficial)", the IPCA's explanation after the plain
     word, in 4 of 10 letters: the new check, and the IPCA's explanation became
     "o índice oficial de inflação" (then 1 of 10, fixed by the correction).
  5. With an empty list of what was left out, the letter still said "Nenhum
     investimento ficou de fora" or "Não entram nesse cálculo os investimentos
     sem dado público" (false: the matured CDB is hidden): the list now goes
     only when it has items, and the left-out words grew.
  6. The judge found two things the letter should fix, and they were fixed:
     "nota de crédito" unexplained (now in the glossary), and "a redução
     continua nas próximas cartas" read as a decision already made.
- **Measured: the letter** (gpt-4.1, 10 per client):

  | | Albert 1st try | accepted | words | Beatriz 1st try | accepted | words |
  |---|---|---|---|---|---|---|
  | Before (6cb2766) | 7/10 | 9/10 | 556 | 0/10 | 10/10 | 517 |
  | After | 7/10 | 10/10 | 601 | 9/10 | 9/10 | 575 |

  Beatriz's 0/10 before was the doubled sign in every first try.
- **Measured: the judge** (2 clients × (the letter + 8 copies broken on one
  criterion, two ways each), 3 runs per letter, 54 calls per model):

  | Judge | Fails what is broken | Passes what is fine |
  |---|---|---|
  | gpt-4.1, first rules ("when in doubt, fail") | 40/48 (83%) | 20/24 (83%) |
  | gpt-5.4-mini, first rules | 47/48 (98%) | 15/20 (75%) |
  | gpt-4.1, final rules | 41/48 (85%) | 24/24 (100%) |
  | gpt-5.4-mini, final rules | 42/48 (88%) | 20/24 (83%) |

  gpt-4.1 still misses Beatriz's cold copy (3 of 3) and her moves without
  reasons (it took a reason from another paragraph). gpt-5.4-mini failed
  Beatriz's real letter for a quote full of market terms ("Selic terminal",
  "p.p.", "política monetária"): a real problem the glossary cannot see, since a
  quote must stay literal. Next: pick quotes without jargon. No sign that
  gpt-4.1 favors its own letters on these labels. About 2,150 tokens per call.
- **Albert:** plan unchanged (reduce Brave 12,000 and Riza 10,000; CDB 48%,
  Tesouro IPCA+ 2029 32%, Ibiuna 20%). Letter: 28 checks, 783 words with table
  and footer, 2 pages with the 3 charts; every term explained (CDI, pontos
  percentuais, Selic, IPCA, nota de crédito, crédito privado, CDB, Tesouro
  IPCA+, multimercado); judge passes all 4 criteria.
- **Beatriz:** plan unchanged. 28 checks, 818 words, 2 pages with the 3 charts;
  judge passes all 4.
- **Checked:** 229 tests (13 new), ruff; both clients from the cache; both
  letters and Albert's sheet read; the report rebuilt in 2 pages (table cells
  and three end-of-paragraph words shortened: the table on page 1 cannot break,
  so one more line pushed it whole to page 2).

## 2026-12-18

### 19:36 · 6cb2766 · The plan's agent rebuilt from market practice: order, spread, what the month leaves

- **What:** the `recommend` step (step 5), its prompt and its checks.
  - **Prompt** (graph `recommend`): rewritten in the structure of OpenAI's GPT-4.1
    prompting guide: role and objective, rules by topic, numbered reasoning
    steps, a reference of reason codes, and a one-line reminder after the data
    (the model follows instructions literally, and the later one wins). No
    examples: the guide warns the model copies them, and both clients had
    already got the same 40/30/30 split.
  - **`analysis`**, a new first field of the answer: the model writes its
    reasoning before its choices (JSON comes out in schema order). Saved in
    `recommendations.json` for the advisor's audit.
  - **Code hands over the numbers the model kept missing:** what the reductions
    may reinvest this month, already in R$ 100 steps (22,000); the purchase
    budget (77,300); how many purchases fit in the 5 moves (`max_purchases`: 3
    with two reductions); each purchase's share range (`min_share_pct`,
    `max_share_pct`).
  - **New plan checks** (27 for Albert's plan): every class below its band gets
    a purchase, and no money goes elsewhere while one stays under its floor; no
    purchase in a class above the middle of its band, counted after the plan's
    reductions; no product above 60% of the month's budget while its class has
    another candidate with research as good (`movement.max_product_share_pct`
    in both profile files, HYPOTHESIS); the reductions use what the month
    allows. A product's name is no longer read as a number ("Tesouro IPCA+
    2035", "WEGE3").
  - **The why of each move comes from code:** `research_behind` (the research
    rule, its theme and the XP report's sentence, word for word). The letter's
    LLM gets the reasons in the client's words (`WHY_MOVE` in
    `src/letter/brief.py`); the advisor sheet shows the quotes.
  - **What the month leaves for the next letters** (`limits_after_plan`): a cap
    still broken after the plan, with what is left and about how many letters
    at the monthly limit. A new block on the advisor sheet, and a new letter
    check (26 in all): such a reduction is said to continue in the next letters.
  - **Measurement:** `scripts/eval_recommend.py` runs five situations (both
    clients; Albert with no reduction; Albert with research favoring only
    stocks; Beatriz with a small budget), chosen with `--scenarios`.
- **Why, and who decided:** *Guilherme* asked for research on the market's best
  practices for agents (prompts, recommendation, context for investment agents)
  to fix the problems found, and to start implementing. The research synthesis
  and its sources are in `notes/pesquisa_boas_praticas.md` (local, not in git):
  OpenAI's GPT-4.1 guide; Anthropic on context engineering and agents; studies
  of LLM investment advice (product bias, arXiv 2503.08750: prompting barely
  moved it; "One Size Fits None", ICLR 2026: portfolios alike across clients;
  "Biased echoes", PLOS ONE 2025); CVM Resolution 30 (art. 3, §5: costs; art.
  5: lock-up periods); the SEC's Reg BI care bulletin; Vanguard on rebalancing.
  So the rules that matter are checks in code, and the prompt only explains
  them. **Hypotheses proposed by Claude, for Guilherme to confirm or veto:** the
  60% cap per product, "the reductions use what the month allows", and "no
  purchase in a class above the middle of its band".
- **Found by measuring, in this order** (each became a rule or a number from
  code):
  1. Our own check read the year in "Tesouro IPCA+ 2035" and the digit in
     "WEGE3" as numbers: a rationale naming a bond or a stock failed even after
     the correction (Beatriz: 0 of 3 before).
  2. 6 moves (2 reductions + 4 purchases), kept after the correction: code now
     gives `max_purchases`.
  3. 79% of the budget (R$ 61,100) in one bond; its `analysis` said why: "to
     keep the plan simple and within 5 moves", read from the prompt's "merge the
     smallest". Reworded, and the 60% check.
  4. Beatriz reduced PETR4 by R$ 13,000 when R$ 19,000 was allowed: the
     reductions check.
  5. A split in R$ 9,042 / 9,040, not R$ 100 steps: the reinvestable amount now
     comes rounded.
  6. Shares above a product's maximum, and "split between them" read as "split
     among all" (6 moves again): code now gives the share range, and the prompt
     says one more product per class is enough.
  7. A stock bought while stocks were above the middle of their band: the
     band-middle check (it then caught 2 WEGE3 purchases in Beatriz's small
     budget, both fixed by the correction).
- **Measured** (gpt-4.1, five situations):

  | Prompt | Runs | Passed on 1st try | Accepted (≤ 2 tries) |
  |---|---|---|---|
  | Before | 15 (3 each) | 4 | 7 |
  | After | 25 (5 each) | 23 | 25 |

  The check fix and the prompt changed together, so the gain is not the
  prompt's alone. Plans still vary between runs (up to 5 distinct in 5); every
  one passes the same checks. Where the research favored only stocks, no plan
  bought one. About 5,000 tokens per plan.
- **Albert:** reduce Brave by R$ 12,000 and Riza by R$ 10,000 (before: R$ 11,000
  each); R$ 77,300 into a large bank's CDB 48%, Tesouro IPCA+ 2029 32%, Ibiuna
  20% (before: 40/30/30). Fixed income 54.2% → 64.5% (before 62.5%), multimarket
  3.0% → 7.0% (before 9.0%), cash 19.3% → 5.0%. Left for the next letters:
  private credit 37.93% (cap 30%, R$ 30,688.51, about one letter) and Riza
  22.28% (cap 20%, R$ 8,806.97); the letter says the reduction continues. 26
  checks, 799 words, 2 pages; judge average 4.5, clarity 3 ("CDB", "Tesouro
  IPCA+", "multimercado", "crédito privado" unexplained).
- **Beatriz:** reduce PETR4 by R$ 19,000 (all its excess); R$ 31,900 into the CDB
  48%, Tesouro IPCA+ 2035 32%, WEGE3 20% (stocks fall under their middle after
  the reduction, so a stock may be bought). 26 checks, 702 words, 2 pages; judge
  average 4.5, clarity 3.
- **Report:** a bullet on the plan's rules and the measurement; counts (29
  checks, 216 tests); Albert's new plan. To stay in 2 pages, four lines went: the
  plan variants of "Hybrid by design", "a cheaper model wherever it measures
  equal" (section 4), the profile names in "Real recommendations", and the edge
  cases listed in "Evaluation at scale".
- **Checked:** 216 tests; ruff; the eval above; both clients end to end; Albert's
  letter read, and his advisor sheet seen in the browser (the quotes under each
  suggestion, "O que fica para as próximas cartas"); report rebuilt, 2 pages.
- **Next, not done:** a glossary from code, so the letter explains each term
  (clarity 3 in both letters); the judge as pass/fail with a critique per
  criterion, measured for true and false positives, and a judge model other
  than the writer's; fund costs and redemption terms from the CVM fund sheet
  (needs a decision: a reduction paid in 30 days cannot pay this month's
  purchase).

### 18:04 · fde9652 · Brave's month from the CVM monthly report: 30/04 for 07/04, 31/05 for 07/05

- **What:** Brave I has no daily quota since it became a FIDC (05/11/2024), so
  until now it had no month return, and Albert's month covered only 63.8% of the
  invested total. Now its month is the return the fund reported to the CVM in its
  monthly report (`inf_mensal_fidc_AAAAMM.zip`, table X_3, senior sub-class, the
  only one with quotas) for May 2025: **+1.29%, from 30/04 to 31/05/2025, in place
  of 07/04 to 07/05/2025**. New column `cvm_report` in `config/asset_master.csv`
  (`fidc_monthly` for Brave); `public_data.cvm_fidc_month` reads the report;
  `market_data.fidc_report_month` picks the month; `month._fidc` computes it.
- **Why, and who decided:** *Guilherme*: "se a gente não tem informação, vamos
  considerar o que a gente tem. Considera 31/5 como dia 7/5 e 30/4 como dia 7/4."
  The rule in code: each day of the window moves to the end of its own month.
- **What this does not hide:**
  - The reported return is used, not the quotas: the report gives the quota with
    2 decimals (1,78 → 1,80 is +1.12%, the fund reported +1.29%).
  - On the letter's real date (07/05/2025) the May report did not exist yet: it
    came out by mid-June. Run on that day, the CVM answers 404 and Brave goes back
    to "no month return" with an alert. The letter of the case uses it because we
    run in 2026.
  - The window has 23 days of April and 7 of May; under this rule May counts.
    April reported +1.19%.
  - The letter says so in its footer ("Brave I só divulga o rendimento uma vez por
    mês, no informe da CVM: entra o de 30/04/2025 a 31/05/2025, no lugar deste
    mês"), the fact's source says it, and the advisor sheet asks to confirm it
    (alert `fund_monthly_report`, replacing `fund_quota_missing` for Brave).
- **Found while checking, and fixed:**
  1. With Brave in, the only asset left out was the matured CDB, which the letter
     hides until the advisor confirms it. The LLM then wrote "Não houve ativos sem
     retorno divulgado neste mês" (false: 13% is left out). New letter check (25 in
     all): with nothing the letter may name as left out, the month says nothing
     about what was left out; the prompt says the same.
  2. The footer's dates (30/04/2025, 31/05/2025) were not facts, so the letter
     failed "every number is in the fact sheet": they are facts now.
  3. Doubled signs after a plural or a comma passed ("Os fundos caíram -2,48%",
     "a maior perda, de -R$ 7.225,00"): the sign check now catches them.
  4. "Os fundos multimercado caíram 2,48%" (Beatriz) gave the return of all funds
     to multimarket funds; "ações e fundos de ações +17,34%" (Albert) gave the
     stocks' return to stocks and equity funds. The two labels now say what they
     cover ("todos os fundos juntos, de todas as classes"; "só as ações").
- **Albert:** month +5.33% (R$ 13,745.50) on 87.0% of the invested total (before:
  +6.88%, R$ 12,821.30, on 63.8%); Brave +1.29%, R$ 924.20; LREN3 31.7% of the gain
  (before 34.0%); still no asset lost. The percentage falls because Brave earns
  near the CDI while stocks rose 17%. Plan unchanged. 25 checks, 761 words, 2 pages;
  judge clarity 3 ("multimercado"), average 4.5.
- **Beatriz:** no FIDC, same month. Her letter was asked three times: two runs
  stopped at the checks (one wrote "R$ 250 mil" for the FGC limit, a number not in
  the facts; one "perda de -R$" twice). The third passed: 25 checks, 717 words,
  2 pages; judge average 4.25.
- **Checked:** 206 tests (the report read from a CVM-shaped file, a 404, Brave's
  month and its dates, two sub-classes with quotas, the footer, the new checks);
  ruff; both clients end to end; both letters read in full; Albert's PDF seen
  (Brave in the chart).

### 12:23 · 8bb51fb · A second client: Beatriz, aggressive profile, a month with losses

- **What:** a made-up test client, `data/clients/beatriz/` (statement written by
  `scripts/build_test_client.py`, profile text written by us), and the rules of a
  second profile, `config/profiles/arrojado.yaml` (bands 50–75% equity, 10–25%
  multimarket, 10–30% fixed income, 0–5% cash; 15% cap per asset; no dividend
  requirement for stocks; 10-year bond horizon; all marked HYPOTHESIS). Nine
  assets added to `config/asset_master.csv`. Real assets and prices: each stock's
  last price is its B3 close of 07/05/2025, and the funds are found on the CVM by
  CNPJ (Opportunity Capital FIA, JGP Strategy Advisory, PIMCO Income Dólar).
- **Why:** *Guilherme* asked for a second client "very different from what we
  have" and "the opposite: if Albert gained, make this one lose". Albert's month
  has no loss at all, so the loss paths had never run on real data.
- **Ran with no change to the pipeline's logic:** every step passed on the first
  run. Then reading the letters found six flaws that Albert's month could not
  show; each became a fix and a test:
  1. The short name of a fund named under CVM Resolution 175 kept "FIF"
     ("Opportunity Capital FIF Ações"): FIF is now a fund word (`names.py`).
  2. The letter called the CDB "a fund without a public quota": the brief gave
     one reason, written for funds, to every asset left out. Each asset now has
     its own reason (`WHY_NO_RETURN` in `brief.py`; prompt says "each with its
     own why"). The footer said "S.A.." and "sem cota pública" for a bond: now
     "Sem cota ou preço diário público", one period.
  3. With no share for a month with a loss, the letter called PETR4 "most of the
     month's fall"; it was 36.4%. A month with a loss now has the largest loser's
     share of the loss (`month.py`, `facts.py`); the prompt forbids "most" without it.
  4. An equity fund (Opportunity) was called "multimercado", even after the brief
     gave each asset its class. New letter check (24 in all): a sentence that says
     multimercado names only multimarket funds.
  5. Albert's letter, rewritten after the prompt change, said "63,8% do total
     investido, o que representa R$ 312.186,20 do patrimônio" and passed every
     check. The total invested in reais is no longer a fact (the letter does not
     need it), and the coverage share is named only by "investido" (equity
     includes the cash: two letters called it "do patrimônio").
  6. The labels of the month's results said "Ganho" even when negative: now
     "Resultado ... (negativo é perda)".
- **Beatriz's letter:** month −5.94% on 90.7% of the invested total (−R$ 19,822.94;
  CDI +1.00%); stocks −7.82% against the Ibovespa's +6.22%; largest loss PETR4,
  R$ 7,225.00, 36.4% of the loss; only TOTS3 gained. Plan: reduce PETR4
  R$ 19,000 (20.0% of equity, over the 15% cap: obligatory); CDB 40%, Tesouro
  IPCA+ 2035 30%, Tesouro Selic 2031 30% of R$ 31,900 (fixed income 8.5% → 16.9%,
  cash 8.4% → 5.0%). MGLU3 −15.84% goes to "let's talk", never to a sale.
  24 checks, 721 words, 2 pages; judge lowest 3 (clarity: "multimercado"), average 4.5.
  Advisor sheet: 1 point to confirm (the case price file also has PETR4 and WEGE3).
- **Albert:** the plan is unchanged (CDB 40%, IPCA+ 2029 30%, Ibiuna 30%). The
  letter was written again by the prompt changes: Brave is "um fundo sem cota
  diária pública na CVM", the month gives "um ganho de R$ 12.821,30" and "63,8% do
  patrimônio investido". 24 checks, 761 words, 2 pages; judge lowest 3 (clarity:
  "CDI" and "Trend Investback" not explained), average 4.5. In one of the runs the
  judge quoted 4 words, failed its own check twice and gave no score: the sheet
  then asks for a careful reading, as designed.
- **Checked:** 199 tests; ruff; both clients run end to end; both letters read in
  full; Beatriz's PDF and advisor sheet seen in the browser (loss bars in red).
- **Not fixed:** "multimercado" goes unexplained in most letters although the
  prompt asks for it (the judge's clarity 3 in both clients).
- **Docs:** README (the test client's command, the second client, 199 tests, 24
  checks), `docs/pipeline.md` (loss-month shares, the class and the reason per
  asset in the brief, the six flaws), `config/README.md` (the two profiles side
  by side), `data/README.md`, `CLAUDE.md` (decisions, status 14), and one line in
  the short report (still 2 pages).

### 00:02 · e09012e · A test locks the model; v1's crossed summaries go in the report

- **What:** `tests/test_rivet.py` fails if any of the 5 graphs stops being
  exactly gpt-4.1 at temperature 0, gets a model override, or lets a run set the
  model or temperature (`useModelInput`, `useTemperatureInput`), or if a graph
  is added or removed. A second test shows the eval scripts' model swap touches
  only a copy, and that the check sees it. The short report now says that v1's
  three summaries fill the wrong slots of its final prompt (profile → macro
  outlook, portfolio → risk profile, macro → portfolio results) and that v1
  makes four gpt-4o-mini calls at temperature 0.5. To keep the report at two
  pages, two other bullets were shortened.
- **Why:** both ideas came from reading other candidates' public repositories
  (ideas only, no code). The lock proves in code what we checked by hand on
  17/12; the crossed slots are a fact about v1 that nobody had shown in our report.
- **Decided by:** *Guilherme* ("pode rodar o 1 e 2").
- **Checked:** the v1 wiring read node by node from
  `data/original/v1_enter_challenge.rivet-project`; the lock test catches a copy
  with temperature 0.5 and `useModelInput: true`; 193 tests; ruff; report rebuilt,
  2 pages.
- **Albert:** letter unchanged (no step reran).
- **Not done:** Brave's return from the CVM monthly FIDC report was analyzed
  (March 1.08%, April 1.19%, May 2025 1.29%; the April report was due up to 15
  days after the month, so it may not have existed on 07/05/2025). Waiting for
  Guilherme's decision; recorded in `CLAUDE.md`.

## 2026-12-17

### 23:51 · 49edbf2 · A change log for everything

- **What:** this file, rebuilt from the whole git history; a working rule in
  `CLAUDE.md`: every change gets an entry here, a commit and a push.
- **Why:** *Guilherme* asked for everything done and changed to be saved and
  tracked, to study the project before the presentation.
- **Checked:** every entry below matches its commit (`git show <hash>`).

### 23:35 · 4f9425b · Stocks take their month from the B3 close

- **What:** a stock's month return is now the B3 daily close (Yahoo Finance,
  `yahoo_symbol` in `config/asset_master.csv`) on the first and last day of the
  window, applied to the value in the statement: the same rule as the funds and
  their CVM quota. The case price file is read only to compare: the alert
  `price_file_differs` lists each stock whose month differs by more than 1 point,
  and the advisor confirms it. New alert `stock_close_missing`; the old
  `price_file_mismatch` and `stock_not_in_price_file` are gone. `run.py` runs
  without a price file. The letter's "Como calculamos" says where stocks come from.
- **Why:** the case calls the price file "unfinished", and it matches no month.
  Its "current price" is the statement's price (closes of 05/04/2024), its "last
  month price" matches no close, and for HAPV3 it puts 2,25, the real close of
  07/05/2025, in the wrong column, so the file shows +76.44% in a month. The real
  month (07/04 → 07/05/2025): HAPV3 +9.22%, LREN3 +18.56%, MRFG3 +10.89%,
  ARZZ3 +30.06% (file: +76.44%, +8.94%, −16.38%, +0.05%).
- **Decided by:** *Guilherme*, between fixing only HAPV3 and taking all four
  stocks from the B3. He chose all four.
- **Albert:** stocks +3.30% → +17.34% (Ibovespa +6.22%); assets with data
  +3.02% → +6.88% (CDI +1.00%); HAPV3's share of the gain 45.6% → 4.0%; LREN3
  now brings 34.0%; no asset lost. Candidates unchanged; MRFG3 no longer "fell
  16%", so it stays under review for its dividends only. ARZZ3's +30.06% raises
  the large-move alert. The plan was asked again: CDB 40%, Tesouro IPCA+ 2029
  30%, Ibiuna 30% (was 40/40/20), still R$ 77,300. Letter: 23 checks passed,
  698 words, 2 pages. Judge: clarity 3 ("multimercados" not explained), rest 5.
  Advisor sheet: 5 points to confirm.
- **Checked:** 191 tests (the letter tests keep a made-up MRFG3 fall, labeled as
  such, so the rules about a loss still have one to check); ruff; the full run;
  the PDF read page by page; the short report still 2 pages.
- **Docs:** `docs/pipeline.md` step 2 (with the comparison table), `data/README.md`,
  `README.md`, `CLAUDE.md`, `docs/report.md`.

### 16:47 · 6be50a9 · The advisor's decisions stay inside the profile; a sober review form

- **What:** `advisor_limits` in step 4. The advisor chooses how the portfolio
  goes back to the profile, never whether. Refused before any model call, with
  every reason: dropping a reduction that fixes a cap or a band (Riza); taking
  out the last purchase of a class below its band (fixed income keeps one of
  C3/C4/C5; multimarket keeps C6); taking out every purchase while there is money
  to invest. A scenario reduction (Brave: rating not confirmed and research
  unfavorable) is judgment and may be kept. A reduction leaves only through
  `keep`, a purchase only through `remove`. `revisao.html` redesigned: black and
  grays, the state in words, four steps, a box per alert and suggestion,
  "obrigatória" where the profile requires it, the limits under the table, and
  one script that writes the `advisor.yaml` text and warns at once of a refusal.
- **Why:** *Guilherme*: an advisor removing too much could take the letter away
  from the client's profile; the earlier sheet had too many colors and it was not
  clear what to accept or refuse.
- **Also verified (no code change):** the 5 graphs run gpt-4.1 at temperature 0,
  with `useModelInput: false`; spend recorded across every measurement ≈ US$ 1.50;
  one letter ≈ 21 thousand tokens ≈ US$ 0.06.
- **Checked:** keep Riza + remove C3–C5 stopped at step 4 with both reasons and
  no model call; the form's states in the browser; 189 tests.

### 00:30 · 2f246fb · Trust and advisor help

- **What:** the letter always fits two pages (if it needs a third, it is printed
  again without a chart, one at a time; text is never cut). Letter checks go to
  23: no order language (imperative, obligation, first person that would trade,
  urgency), no reference to a chart, and the month names its largest loss and its
  size. Every fact records its source. Step 8, the judge (graph `judge_letter`):
  a second LLM scores clarity, tone, no pressure and the why of each suggestion,
  quoting the weakest passage, which code checks; it never edits or blocks a
  letter. Step 9, the advisor sheet (`revisao.html`) and `advisor.yaml` (remove,
  keep, confirmed, note).
- **Why:** *Guilherme* chose these five after a review of what was missing.
- **Measured:** the judge caught 4 of 4 letters spoiled with words apart from its
  rules, 12/12 answers accepted first try; an "honesty about losses" criterion
  caught 0 of 4 and became the code check above.
- **Checked:** 181 tests; remove C3 gave a new valid plan and letter.

## 2026-12-16

### 00:53 · 5e6045d · The case's three suggested improvements

- **What:** returns: each asset's gain or loss in reais and its share of the
  month's gain, as a chart. Trend Investback found on the CVM; Brave I's CNPJ
  became a FIDC with no daily quota, so its alert asks the advisor to check with
  the manager. Buy and sell: a Tesouro suggestion names the bond closest to the
  profile's 5-year horizon (a hypothesis) with the day's rate (Tesouro
  Transparente). Formatting: the letter's own font (DejaVu Sans), labels measured
  with it, "R$" never split from its amount, `email.eml` with the PDF attached.
  Coherence: a check rejects a scenario that praises a holding the plan reduces.
- **Why:** the case lists these three improvements; the coherence check came from
  a letter that praised Riza and then suggested reducing it.
- **Checked:** 132 tests; report still 2 pages.

## 2026-12-15

### 10:51 · a591ddf · The model can vary even at temperature 0

- A run from a fresh clone, following the README with no caches, passed every
  step in about 50 seconds. Its plan split R$ 77,300 as 50/30/20 instead of
  40/40/20; both pass the same checks. Noted in the report.

### 10:49 · cc018f3 · The graphs run in the Rivet app with a run's inputs

- Every LLM step saves the inputs its graph received
  (`graph_inputs/<graph>.json`), and `scripts/rivet_demo.py` writes a copy of the
  project with them as default values, so Run in the Rivet app works.
- `.claude/settings.local.json` is no longer tracked (machine settings).

### 10:31 · 2e3f0b5 · The case's short report

- `docs/report.md` (English, like the case brief) and `scripts/build_report.py`,
  which prints it with the letter's Chromium and fails past two pages.

### 00:23 · 9634de6 · Step 7: the letter as a checked PDF

- Jinja2 template and stylesheet; Chromium (Playwright) prints A4; two SVG charts
  drawn by our code with labels that are facts. The PDF is read back: at most 2
  pages, every piece of the checked letter present, every number known. 117 tests.

## 2026-12-14

### 23:59 · 444b35c · One package shape per step

- Each step: `*_schema.py` (contract with the LLM), `*_checks.py` (pure
  functions), `<step>.py` (glue). Shared modules for paths, files, config and
  text; docstrings, type hints, ruff. README rewritten; details moved to
  `docs/pipeline.md`. Albert's outputs identical before and after; 100 tests.

### 23:12 · 28b842b · Step 6: the letter, written from a fact sheet

- Code writes every number the letter may use, in PT-BR, with the words that
  name it; the LLM (gpt-4.1) writes five paragraphs and sees no name, account or
  statement. Code adds the fixed parts and checks every number, sign, direction,
  period, quote and the legal notice. The v1 letter fails these checks.
- Measured: gpt-4.1 5/5 first try; gpt-4.1-mini 5/5 but skipped the CDI in 4 of 5.

### 22:51 · 765fa9b · Step 5: the plan, LLM chooses and code counts

- The LLM chooses reductions in BRL and purchases as shares of the month's
  budget; code computes the budget and every amount (with amounts in BRL,
  gpt-4.1 missed the total in 5 of 5). Every LLM step now follows
  `src/llm/checked_call.py`: call, check, one correction, stop.
- Measured: gpt-4.1 5/5; gpt-4.1-mini 0/5.

### 22:19 · d0c1263 · Step 3: the research view, with quotes checked

- Six themes, one direction each from a closed list, a quote as evidence, checked
  word for word; once a month for every client. With it, Brave I moves from
  review to reduce. Measured: gpt-4.1 5/5; gpt-4.1-mini 4/5.

### 22:06 · 5f5b7e0 · Review of steps 1–3

- Old CVM files (column `CNPJ_FUNDO`) and month-turn holidays handled; clearer
  errors; findings recorded in `CLAUDE.md` (the statement's fund "rentabilidade"
  is since purchase, not the month).

### 21:56 · fa1725c · Step 4: the risk profile as rules

- `config/profiles/moderado.yaml`: rules R1–R5, every hypothesis marked; four
  lenses per asset (suitability, weight, research, facts); a large drop asks for
  a review, never a sale.

### 20:59 · 2cb0040 · Step 2: the month in code

- Window 07/04 → 07/05/2025; funds from the CVM daily quota by CNPJ; CDI,
  Ibovespa and the IPCA already published on the letter's date; allocation,
  concentration, idle cash; alerts for the advisor. (Stocks came from the case
  price file until 4f9425b.)

### 19:30 · 0671850 · Step 1: the statement, extracted and checked

- gpt-4.1 extracts to a strict schema; 50 checks (totals, allocations, quantity ×
  price, every value written in the statement); one correction, then stop.
  Measured: gpt-4.1 10/10; gpt-4.1-mini 8/10.

### 19:10 · ed29f46 · The case files are versioned

- *Guilherme* made the repository private, so the case files live in `data/`
  (never make it public: the XP report forbids redistribution).

### 19:10 · 41100da · Rivet from code

- `@ironclad/rivet-node` runs the graphs; the v1 project loads.

### 18:57 · b6b7f40 · Project skeleton

- `run.py`, requirements, `data/README.md`, `CLAUDE.md`, `.env.example`.
