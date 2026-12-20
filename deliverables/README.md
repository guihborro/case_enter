# Deliverables

The files a run writes stay in `output/`, which git does not keep. The ones
worth seeing without running anything are copied here by
`python scripts/collect_deliverables.py`, from the runs of
`python run.py --client <client> --date 2025-05-07`.

| File | What it is |
|---|---|
| [albert_letter_2025-05-07.pdf](albert_letter_2025-05-07.pdf) | **The case's letter:** Albert's monthly letter, in Portuguese, 2 pages |
| [albert_advisor_sheet_2025-05-07.pdf](albert_advisor_sheet_2025-05-07.pdf) | The review sheet the advisor gets with that letter, printed from `revisao.html`: what to confirm before sending, each suggestion with its reason, the judge's reading, the decisions. It is internal and never goes to the client |
| [beatriz_letter_2025-05-07_test_client.pdf](beatriz_letter_2025-05-07_test_client.pdf) | A made-up test client, not part of the case: aggressive profile and a month of losses, run with the same code ([data/clients/beatriz/README.md](../data/clients/beatriz/README.md)) |

The other deliverables of the case:

- **The short report:** [docs/report.pdf](../docs/report.pdf).
- **The revised workflow:** the five LLM graphs in
  [rivet/monthly_letter.rivet-project](../rivet/monthly_letter.rivet-project),
  run by the Python pipeline. See [How it works](../README.md#how-it-works).
- **The code and every file needed to run it:** the repository.
