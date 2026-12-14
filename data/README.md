# Case data

The case files are **not versioned**: the XP research report forbids redistribution
and this repository may be public. Download them from the case Google Drive folder
(`[External] Challenge`) and save them with the names below.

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

## Why this layout

- `clients/<id>/` holds what is specific to one client (statement and risk profile).
  A new client is a new folder; the pipeline takes the folder name as `--client`.
- `research/` and `market/` are shared by every client in the same month.
- `original/` keeps the first version of the workflow (v1) and its letter, used as the "before".
- `external/` is a cache for public data downloaded by the pipeline (BCB, CVM, B3 prices).
