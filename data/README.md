# Case data

The case files come from the case Google Drive folder (`[External] Challenge`).
They are versioned only because this repository is **private**: the XP research
report forbids redistribution, so never make the repository public with them.
The table maps each file to its original name in the Drive.

| Path in this repo | Original name in the Drive | Drive file ID |
|---|---|---|
| `clients/albert/statement.txt` | `Input/XP - Albert's portfolio.txt` | `1hnBnwLcZcXqmjmQNTEG5Xmn0MkXq9-mn` |
| `clients/albert/statement.pdf` | `Input/XP - Albert's portfolio.pdf` | `1XeYYyXM_sgHFjJ8F5z1TgSx6uFwxBGnm` |
| `clients/albert/risk_profile.txt` | `Input/XP - Albert's risk profile.txt` | `19hi1gGQrM2v6yApt4aeBtlCqmztf7n3M` |
| `clients/albert/risk_profile.pdf` | `Input/XP - Albert's risk profile.pdf` | `1dH6u6hBcBWmWYqk5dy7WJ6Ute63nUg46` |
| `research/xp_macro_2025-02-06.txt` | `Input/XP - Macro analysis.txt` | `1iNicLj2RTn_4q56rKlxzW6u9MPuPlWq0` |
| `research/xp_macro_2025-02-06.pdf` | `Input/XP - Macro analysis.pdf` | `1hHjjz0JGWPmEcnHA5GaM4qcR5N5zhGaj` |
| `market/stock_prices_2025-05-07.csv` | `Input/profitability_calc_wip.csv` | `1wW5fKXsUmaV3x7hlJBqn9fZ9p7-sElUX` |
| `original/case_readme.docx` | `README.md.docx` | `1wSPhsDoBg0p_rZtHc5cm_c1gCppvHTRA` |
| `original/v1_enter_challenge.rivet-project` | `enter_challenge.rivet-project` | `1SXquNzhMYke5052anWra2GM8y_4O7jTL` |
| `original/v1_output_letter.docx` | `Output/output_letter.docx` | `1GUw_Fp_fhfsutAPXatopC1xiYcFF74nN` |

Open a file by ID at `https://drive.google.com/file/d/<ID>/view`.

## The test client (not from the case)

`clients/beatriz/` is a made-up client, written by us on 18/12/2026 to test what
Albert's month cannot show: another profile (aggressive) and a month with
losses. Name, account and profile text are made up; the assets and their prices
are real (B3 closes of 07/05/2025; funds found on the CVM by CNPJ), so steps 2
and 4 read real data. `statement.txt` is written by
`scripts/build_test_client.py`. Details in `clients/beatriz/README.md`.

## Why this layout

- `clients/<id>/` holds what is specific to one client (statement and risk profile).
  A new client is a new folder; the pipeline takes the folder name as `--client`.
- `research/` and `market/` are shared by every client in the same month.
- `market/stock_prices_2025-05-07.csv` stays as it came, but the letter does not
  use it: the case calls it unfinished, and it matches no month (its "current
  price" is the statement's, from April 2024; for HAPV3 its "last month price"
  is the real close of 07/05/2025, so the file shows +76.44% in a month). Step 2
  takes each stock's month from the B3 closes and shows the advisor where the
  file differs (docs/pipeline.md, step 2).
- `original/` keeps the first version of the workflow (v1) and its letter, used as the "before".
- `external/` is a cache for public data downloaded by the pipeline (BCB, CVM, B3 prices).
  Code reads a saved file first and downloads only when it is missing. The small
  files the letters of 07/05/2025 read (`bcb/`, `tesouro/`, `yahoo/`, about 90 KB) are
  versioned, so a clone gives the same numbers without asking Yahoo; the CVM
  files (`cvm/`, about 25 MB) are downloaded on the first run.
