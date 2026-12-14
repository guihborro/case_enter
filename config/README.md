# Configuration

Facts and rules written once and reviewed by a person. The LLM never edits them.

## asset_master.csv

One row per asset that appears in a statement, keyed by the name exactly as the
statement writes it.

| Column | Meaning |
|---|---|
| `statement_name` | Ticker or name as written in the statement |
| `kind` | `stock`, `fund` or `bond` |
| `asset_class` | Economic exposure used for allocation: `fixed_income`, `multimarket`, `equity` (cash is added by the code) |
| `sub_class` | Finer label: `postfixed`, `inflation`, `credit`, `macro`, `long_biased`, `equity_fund`, `stock` |
| `private_credit` | `yes` if the fund is a private credit fund (CP) |
| `cnpj` | Fund CNPJ in the CVM registry, used to read the daily quotas. Empty when not confirmed |
| `current_ticker` | Ticker the stock trades under today, when it changed |
| `note` | Why a value is what it is |

How the fund CNPJs were found (14/12/2026): search by name in the CVM registry
(`registro_fundo_classe.zip` and the legacy `cad_fi.csv`, dados.cvm.gov.br),
choosing the "Advisory" class when the statement says Advisory, and checking
that the class has daily quotas for April and May 2025. Two funds were not found
by name and are left without CNPJ: their monthly return is not computed and the
advisor gets an alert. A guessed CNPJ would put a wrong number in the letter.

Classification choices to review:
- Truxt Long Bias is legally a multimarket fund but is counted as equity,
  because it holds mostly stocks.
- Brave I is a private credit multimarket fund: counted as multimarket, and in
  the private credit share.
