# V3 repository audit

The project is a Streamlit modular monolith rooted at this checkout. The entry point is `app.py`, with pinned runtime dependencies and Pytest regression tests. The pre-V3 working tree already contained uncommitted historical, agent, stress and reporting work. Git has no checked-in CI workflow in this checkout. The existing public deployment was left untouched.

| Area | Observed implementation | Open work |
| --- | --- | --- |
| Weekly data and analytics | Validated four-sheet workbook, FundPulse, SmartFlow, XAI, Risk Radar and investigation | Keep source sheet contracts. Do not infer cumulative flows from an unspecified reporting interval. |
| Monthly ingestion | Eight releases, horizontal headers, source cells, normalized hierarchy, canonical CSV, revision ledger and validation report | Add verified support for legacy XLS and additional header formats using real or documented fixtures. No authoritative publication timestamps are available locally. |
| Forecasting | Existing walk-forward evaluation and baselines in Forecast Lab | Preserve models and evaluation. Audit time and memory separately. |
| AI | Native Gemini tools, bounded orchestration, deterministic fallback and confirmations for stress | Complete specialized analytics tools, tighten deadlines and per-session rate limits. The old intent classifier remains as a compatibility path with its own tests. |
| Historical anomaly | MAD and Isolation Forest with retrospective scoring, feature evidence and synthetic evaluation | Date filters, downloads and checks across historical periods. |
| Stress and reporting | Scenario Studio with deterministic stress arithmetic and confirm-before-run, evidence-backed English/French reports | Add scenario downloads, editable proposal review, financial indicator selection and capital flow reporting. |
| Production | Streamlit dependency pins and instructions | No validated remote update adapter, role enforcement, notification center or CI automation found. |

## Source coverage and financial checks

Every weekly sheet covers 2026-01-02 through 2026-11-09. The validated loader returned 308 net-asset rows, 220 index rows, 528 portfolio rows and 308 flow rows. Four portfolio financial cells are missing. Weekly amount scale and capital-flow measurement intervals are unspecified.

Monthly balances cover January 2005 through August 2026 for the non-monetary aggregate and December 2011 through August 2026 for Actions, Diversifiés and Obligations. Canonical counts are 8,320, 6,018, 5,487 and 6,018 respectively. The 47,101-row vintage ledger contains 21,081 identical older duplicates and 177 revisions. The reconciliation ledger records 2,599 lower-level subtotal discrepancies. See [historical source audit](historical_data_audit.md) and [dictionary](historical_data_dictionary.md). Monthly gross assets, weekly net assets and the weekly bond buckets have distinct definitions.

## Protection, reliability and baseline

The [SHA-256 manifest](v3_protected_baseline.json) covers XAI, its weekly loaders and calculations, SmartFlow inputs, weekly package pins, app wiring and styling entry points, and the nine original Excel files. Text is normalized to LF to permit checkout differences on Windows and Linux; workbook hashes are byte-exact. Keep existing XAI filters and chart/export tests alongside the protection check. Any new UI styling must remain local to its own surfaces.

Baseline command `python -B -m pytest -q -p no:cacheprovider` returned **157 passed in 52.87 seconds** on Windows. One local instrumented load measured 2.58 s for the weekly workbook, 0.50 s for the monthly canonical CSV and 9.54 MB peak Python-traced allocations over the two loads combined. These are single-run baseline observations, separate from process RSS, browser render time and Cloud startup.

The Git index did not list tracked `.streamlit` files or `.env`. The existing ignore rules cover common local credentials. This path check does not establish that the Git history is secret-free. No credentials were read or printed. No deployment or remote changes were made.
