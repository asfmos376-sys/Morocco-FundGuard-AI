# Five-minute Morocco FundGuard AI demonstration

Use the checked-out datasets. Keep Gemini disabled to demonstrate the deterministic path, or sign in with an existing authorized configuration before the session. Report periods and financial measures are independent across frequencies.

| Time | Screen and action |
| --- | --- |
| 0:00–0:35 | Open Executive Dashboard. Show the latest dates, the weekly market series, and the French workspace labels. Search for the Data Quality Center and open the matching module. |
| 0:35–1:10 | In Data Quality Center, show the 1,364 weekly rows, four missing portfolio values, and 177 historical revisions. Check the original monthly workbook fingerprints and download the findings. |
| 1:10–2:00 | Open Market Intelligence. Choose monthly correlations, Actions and Obligations, and January 2024 through August 2026. Inspect paired changes, sample counts, and the trailing correlation. Switch to weekly capital flows and point out the unspecified measurement interval. |
| 2:00–2:50 | In Risk Command Center, review the weekly calculated signal grid. Switch to monthly Actions, review a flagged month, and open calculated feature and workbook evidence. Explain that the joint signal is retrospective and empirical. |
| 2:50–3:25 | In FundCopilot, ask “Weekly market share of Actions” or “Show monthly indexed gross assets for Actions from 2024-01 to 2026-08”. Inspect evidence and tool results. |
| 3:25–4:15 | In Scenario Studio, configure a monthly Actions baseline for 2026-08-01 and a direct equity valuation shock of −15%. Review, confirm, then download the hypothetical result. |
| 4:15–5:00 | In Financial Reports, choose monthly Actions with August 2026 inside the reporting period. Include the confirmed stress scenario. Export PDF, CSV and JSON. Trace one report entry through its evidence ID to the workbook sheet and cell. |

## Optional operator demonstration

Use an isolated review directory to demonstrate [weekly release reconciliation and rollback](v3_weekly_ingestion.md).
Show the difference between the 2,601 raw export lines and the 1,364 baseline financial records before opening the release audit.

## Verification commands

`python -m pip install -r requirements-dev.txt`

`python -B -m pytest -q -p no:cacheprovider`

`python -m streamlit run app.py`
