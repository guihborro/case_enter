# Configuration

Facts and rules written once and reviewed by a person. The LLM never edits them.

| File | What it holds |
|---|---|
| `profiles/moderado.yaml` | Rules of the moderate risk profile (R1 to R5), applied by code to every moderate client |
| `profiles/arrojado.yaml` | Rules of the aggressive profile, same keys; written for the test client Beatriz |
| `asset_master.csv` | Every asset that appears in a statement: class, segments, credit quality, CNPJ |
| `universe.csv` | What may be suggested as a new purchase |
| `research_mapping.yaml` | How the house macro view turns into favorable or unfavorable segments |
| `letter.yaml` | The letter's fixed texts: title, greeting, headings, signature, legal notice; the glossary of market terms |

## profiles/moderado.yaml

Written from the profile text (`data/clients/albert/risk_profile.txt`). The
client's profile is read from the line "Classificação do Perfil de
Investimento" and selects the file.

- **R1, stocks:** "consolidated companies that historically pay dividends"
  becomes: at least 10 years of trading, and dividends or JCP in at least 4 of
  the 5 calendar years before the reference date (data: Yahoo Finance).
- **R2, fixed income:** "BB+ or better" is read on the Brazilian national
  scale. On the global scale Brazil itself is BB, which would exclude the
  government bonds the profile names as examples.
- **Funds:** the profile names only stocks and fixed income. Our decision:
  multimarket and equity funds are allowed inside their bands; a private credit
  fund must meet R2.
- **R3, bands; caps; R4, monthly limit:** hypotheses, marked in the file, to be
  replaced by XP's own suitability policy.
- **R5:** a monthly drop of 15% or more asks for a review, never a sale.
- **Spreading the month's purchases** (`movement.max_product_share_pct`, 60%):
  one product takes at most 60% of a letter's purchases while its class offers
  another product with research as good. Like the bands, the number is ours, not
  XP's. With two rules that live in code (`src/recommend/plan_checks.py`: no
  purchase in a class above the middle of its band, and the reductions use what
  the month allows), it was proposed by Claude after the research on market
  practice and confirmed by Guilherme on 20/12/2026.

## profiles/arrojado.yaml

Written for the made-up test client Beatriz (`data/clients/beatriz/`), from a
profile text in Albert's format; every number is a HYPOTHESIS marked in the
file. Same keys as the moderate profile, so the code did not change:

| Rule | Moderado | Arrojado |
|---|---|---|
| Goal | preserve purchasing power | grow above inflation and the CDI, accepting swings |
| Stocks (R1) | 10 years listed, dividends in 4 of 5 years | 5 years listed, no dividend requirement |
| Bands: fixed income / multimarket / equity / cash | 55–70 / 5–15 / 15–25 / 0–5% | 10–30 / 10–25 / 50–75 / 0–5% |
| Caps: private credit / one asset | 30% / 20% | 15% / 15% |
| Monthly limit on purchases | 20% of equity | 25% of equity |
| Tesouro horizon | 5 years | 10 years |

## asset_master.csv

One row per asset that appears in a statement, keyed by the name exactly as the
statement writes it.

| Column | Meaning |
|---|---|
| `statement_name` | Ticker or name as written in the statement |
| `kind` | `stock`, `fund` or `bond` |
| `asset_class` | Band the asset counts in: `fixed_income` (fixed income and credit), `multimarket`, `equity`; cash is added by the code |
| `sub_class` | Finer label: `postfixed`, `inflation`, `credit`, `macro`, `long_biased`, `equity_fund`, `stock` |
| `segments` | What the macro view can affect, separated by `;` (see `research_mapping.yaml`) |
| `private_credit` | `yes` for private credit funds (CP) |
| `credit_grade` | `sovereign`, `investment_grade` or empty when not confirmed (R2) |
| `cnpj` | Fund CNPJ in the CVM registry, used to read the daily quotas; empty when not confirmed |
| `current_ticker` | Ticker the stock trades under today, when it changed |
| `yahoo_symbol` | Symbol on Yahoo Finance: the B3 closes of the month (step 2) and the dividend history (R1) |
| `advisor_note` | In Portuguese, added to the advisor's alert about the fund's month |
| `cvm_report` | Empty: the daily quota (`inf_diario_fi`). `fidc_monthly`: a FIDC, read from its monthly report (`inf_mensal_fidc`), docs/pipeline.md step 2 |
| `note` | Why a value is what it is |

How the fund CNPJs were found (14/12/2026): search by name in the CVM registry
(`registro_fundo_classe.zip` and the legacy `cad_fi.csv`, dados.cvm.gov.br),
choosing the "Advisory" class when the statement says Advisory, and checking
that the class has daily quotas for April and May 2025. A guessed CNPJ would put
a wrong number in the letter, so a fund whose month cannot be computed gets an
alert for the advisor instead.

Two funds needed a second search (16/12/2026):
- **Trend Investback** is registered as TREND INB FIC RF Simples (37.910.132/0001-60):
  INB stands for Investback, XP's card cashback, which is invested in this fund.
  It has daily quotas, so its month is computed.
- **Brave I FIC FIM CP** (35.726.300/0001-37) became BRAVE 90 FIC FIDC, with the
  same CNPJ, on 05/11/2024. A FIDC reports no daily quota, only a monthly
  report, so it has `cvm_report: fidc_monthly`: its month is the return it
  reported for the month the window ends in (decision of 18/12/2026,
  docs/pipeline.md step 2). The statement still calls it by its old name, one
  more sign that it is older than the letter date.

Classification choices to review:
- Brave I is a private credit fund (FIM CP in the statement, FIDC since
  11/2024): it counts in the fixed income and credit band and in the private
  credit cap. Its credit
  quality is not confirmed, so R2 is "unconfirmed".
- Truxt Long Bias is legally a multimarket fund but counts as equity, because
  it holds mostly stocks.
- Riza Lotus Plus is `investment_grade` because its ANBIMA class is "Renda Fixa
  Duração Livre Grau de Investimento". Trend Investback is an RF Simples fund,
  which by rule holds at least 95% in government or low-risk bonds.

## universe.csv

What may be bought: the eight stocks of the case price file that the client
does not hold (each still has to pass R1), Tesouro Selic, Tesouro IPCA+ and a
generic CDB from a large bank. `tesouro_type` names the Tesouro Direto title:
the rules pick the bond of that type on sale on the letter's date that matures
closest to the profile's horizon (`products.bond_horizon_years` in the profile,
5 years, a HYPOTHESIS), with its rate of the day. Columns as in the asset master, without the
statement-only ones (CNPJ, ticker change) and without `private_credit`: nothing
in the universe is private credit. A large bank's CDB is bank credit within the
FGC guarantee, so it does not count toward the private credit cap (a HYPOTHESIS,
like the cap). An existing holding is offered as a purchase only when the
universe has nothing for its class (today: multimarket).

## research_mapping.yaml

The XP research report is macro only and never recommends an asset class. The
LLM reads it into themes with a closed set of directions (for example "selic:
rising"), each with a quote from the report; this file says what each direction
means for each segment (for example "selic rising: post-fixed bonds
favorable"). Keeping it here makes the translation reviewable and the same for
every client.

## letter.yaml

The parts of the letter that are the same for every client, in Portuguese:
title, greeting, headings, signature and legal notice, and the subject and
body of the email that carries the PDF. Code puts them around
what the LLM writes, so compliance reviews them once. They hold no numbers:
every number in the letter comes from the fact sheet. The greeting is neutral
("Olá, Albert,") because the statement does not say the client's gender.

It also holds the glossary: each market term the letter may use (CDI, Selic,
IPCA, CDB, multimercado, crédito privado...), the ways it is written, and a
short explanation in plain Portuguese. The first time the letter uses a term,
the same sentence must carry its explanation, word for word: a check in code,
since asking the LLM to "explain each technical term" left terms unexplained
in every letter the judge read. The explanations are a hypothesis, to review
with compliance; a term the judge finds unexplained is added here (as "nota de
crédito" was on 18/12/2026).

## Not here: advisor.yaml

The files above hold rules for every client, reviewed once. The advisor's
decisions are about one letter, so they live next to it, in
`output/<client>/<YYYY-MM>/advisor.yaml`, and git does not keep them: they
carry client data. They can narrow what these rules allow (leave a purchase
out, keep a holding reduced for the scenario), never widen it or take the
portfolio past the profile: a reduction that fixes a cap or a band stays, and
every class below its band keeps a purchase. Every check runs again. The keys and what each one changes are in the README ("The
advisor's loop") and in `docs/pipeline.md`, step 9.
