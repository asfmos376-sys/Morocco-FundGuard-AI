# V3 implementation plan

| Order | Work | Acceptance |
| --- | --- | --- |
| A | Establish repository and financial data baseline. Preserve XAI source, wiring, styling, dependencies and workbook bytes. Publish an on-demand Data Quality Center using the existing Pandas-compatible files. | Baseline and post-change tests pass. Quality figures tie to repository artifacts and CSV exports. Missing artifacts stay visible. |
| B | Expand validated agent tools. Add historical, exposure, flow and correlation views. Add a Risk Command Center and extend the anomaly, stress and reporting UX. | Category, unit, frequency, horizon and sample checks are deterministic. Synthetic results and hypothetical stress remain tagged. Mock Gemini failures keep core functions available. |
| C | Improve executive navigation and search, add evidence-linked notifications and localize new UI. | All navigation destinations work. Shared styles and protected XAI wiring remain unchanged. |
| D | Verify official endpoints and release formats. Stage downloads, validate in isolation, publish atomically, add optional manual workflow, CI and security tests. Benchmark startup, parsing, scoring and reports. | A bad source or interruption preserves the prior release. Scheduled updates stay disabled until verified. Linux and Windows checks report actual timings and results. |
| E | Evaluate optional authorization and user preferences after the mandatory stages. | The public demo runs without credentials or mandatory storage. Any write actions enforce authorization on the server. |

The final checkpoint adds an independently verified local weekly promotion and rollback path. Consult [progress](v3_progress.md) for remaining environment and product acceptance checks.

Retain the existing modular monolith and pinned XAI dependencies. Normalized CSVs are an appropriate initial storage choice because the local canonical monthly file contains 25,843 observations and already feeds the validated registry. Revisit Parquet or DuckDB only if measured scale warrants another format. Risks include unknown upstream publication dates, overlapping aggregates, non-exhaustive financial subtotals, missing cash-flow interval definitions, API quotas, untracked source artifacts and Streamlit session lifetime.
