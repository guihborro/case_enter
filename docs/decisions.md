# Key decisions, trade-offs and known limits

Part of the [monthly investment letter, v2](../README.md). The short report
([report.md](report.md)) gives the approach in two pages; this page lists each
decision with what it costs, and what the project does not do yet.

## Key decisions and trade-offs

Each choice below gained something and gave something up. Who decided and
when is in [CHANGELOG.md](../CHANGELOG.md); each step's details are in
[docs/pipeline.md](pipeline.md).

| Decision | What it gains | What it gives up |
|---|---|---|
| **Code computes every number; the letter's LLM copies them from a fact sheet** | Every number in the letter is exact, has a source and is checked | Freer wording: a number must sit in a sentence with a word that names it, so some sentences read stiff. More code to keep |
| **Python for data, rules and checks; Rivet for the LLM calls** | The prompts stay in Enter's tool, visible as graphs; what must be exact is plain, tested Python | Two runtimes (Python and Node). Rivet 1.25 sends a temperature and a token limit to every model, so gpt-5.x would need a patch |
| **gpt-4.1 at temperature 0 in all five LLM steps, chosen by measuring** | It measured best in every step against gpt-4.1-mini (statement 10/10 accepted against 8/10, plan 5/5 against 0/5; [Evaluation](engineering.md#evaluation)). With the cache, a rerun gives the same letter | Not the newest model. A new run may still choose another plan (every variant passes the same checks). As a judge, gpt-5.4-mini failed a few more broken letters (88% against 85%) but also failed sound ones (it passed 83%, against 100%) |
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
  ([docs/report.md](report.md), section 4).
- **Tested on Windows.** The code has no Windows-only path and the letter's
  font travels inside the page, but macOS and Linux were not run.
