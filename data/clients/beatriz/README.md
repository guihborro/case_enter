# Beatriz: a made-up test client

Not part of the case. The case has one client (Albert, moderate profile); Beatriz exists
to show that the same pipeline serves another client and another profile by
configuration alone, and to run what Albert's month never does: a month with losses.

| | Albert (case) | Beatriz (test) |
|---|---|---|
| Profile | Moderado (`config/profiles/moderado.yaml`) | Arrojado (`config/profiles/arrojado.yaml`) |
| Mostly in | Fixed income and private credit funds | Stocks and equity funds |
| Idle cash | 19.3% of equity | 8.4% of equity |
| The month (07/04 → 07/05/2025) | Every asset with data gained | Most assets lost |
| Statement dates | April 2024 (stale, an alert) | 07/05/2025, the letter's date |

**Made up:** the client, the account, the quantities, the average prices, the
investment dates and the amounts invested in each fund. The profile text
(`risk_profile.txt`) was written by us, in the layout of Albert's.

**Real:** the assets, each stock's last price (the B3 close of 07/05/2025, Yahoo
Finance) and the funds, found on the CVM by CNPJ (`config/asset_master.csv`). So step 2
finds real public data, and the month in the letter is the real one.

`statement.txt` is written by `scripts/build_test_client.py`, which computes every total,
allocation and return the way the statement shows them. To change the client, edit the
script and run it again.

## What her letter of 07/05/2025 found (18/12/2026)

Every step passed on the first run. Reading the letter found six flaws Albert's
month could not show (a CDB called a fund, an equity fund called multimarket,
"most of the fall" for a 36% share, among others); each is fixed and has a test.
The list is in `CHANGELOG.md` (18/12/2026) and in `docs/pipeline.md`, step 6.
