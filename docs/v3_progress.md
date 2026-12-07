# Suivi de RASSID AI

## Intelligence financière connectée · 07/12/2026

La synthèse hebdomadaire, les parcours d’analyse, la couverture des anomalies et les nouveaux scénarios fonctionnent localement à partir des tables validées. Le parcours jury, les contrôles et les limites sont documentés dans [Intelligence financière connectée](rassid_connected_intelligence.md).

Régression finale : 210 tests réussis. Les contrôles d’intégrité des modules protégés et des neuf classeurs d’origine ont réussi.

## Refonte RASSID AI · 01/12/2026

L’identité RASSID AI et le français par défaut sont en place. Les six espaces reprennent les parcours existants. Le tableau de bord utilise les observations hebdomadaires validées et l’Assistant RASSID propose des questions en français reliées aux outils financiers existants.

Les contrôles de navigation couvrent le parcours de chaque module, les raccourcis de l’accueil, la conservation des filtres et le passage à l’anglais. Les empreintes de sept fichiers protégés et des neuf classeurs d’origine concordent avec le manifeste historique.

La suite historique du commit `6ce6288` a réussi ses 182 tests en copie isolée. La suite finale RASSID AI a réussi ses 189 tests. Sept captures Edge documentent les vues sur ordinateur, tablette et mobile.

[Validation](v3_final_acceptance.md) · [Démonstration](v3_demonstration.md) · [Captures](v3_navigation_redesign.md#captures-rassid-ai)

## Historique V3

## Foundation checkpoint

Completed the repository audit, implementation plan, protected file baseline and Data Quality Center. The center reads the existing weekly tables and monthly canonical, validation and revision artifacts. It displays coverage, observation freshness, local artifact timestamps, missing values, duplicate counts, revision dispositions, findings, and on-demand source checksum verification. Coverage, findings and revision summaries export as CSV. No production financial records or source files were written.

| Feature | Implemented | Tested | Limitations |
| --- | --- | --- | --- |
| Explainable AI protection | SHA-256 manifest for source and workbook files, shared pins and selected app entry points | Source, workbook, wiring and dependency regression test plus existing XAI tests | Cross-browser visual comparison was not performed |
| Weekly and monthly inventory | Counts, coverage, freshness and missing-data handling | Local workbook and canonical monthly artifact tests | Workbook modification time is a local artifact timestamp |
| Monthly quality audit | Revisions, findings, source checksum checks and exports | Reconciles to the existing ledger and eight source workbooks | Earlier pipeline runs did not record ingestion timestamps |
| Legacy formats and updates | Existing XLSX loader retained | Existing ingestion tests exercised | XLS parser, additional header fixtures and verified remote updates remain pending |
| AI, forecasting, anomaly, stress and report modules | Existing versions retained | Included in the regression suite | V3 expansion remains pending |

Files created in this stage are `src/data_quality.py`, `tests/test_v3_foundation.py` and the four `docs/v3_*` files. `app.py` registers the new tab, and `README.md` links to the center and audit. The working tree already held the prior V2 changes identified in the audit. No commit, push or deployment was performed.

## Test record

- Pre-change baseline: 157 passed in 52.87 seconds.
- First Stage A run: 159 passed, 1 failed in 52.06 seconds. The quality CSV control passed the filename positionally, while the existing XAI export test's global download hook expects a keyword. The fix was limited to the new quality control.
- Final Stage A run: **160 passed, 0 failed, 0 skipped in 52.05 seconds**. Explainable AI export and protected hash tests passed.

## Stage B checkpoint

The Stage A baseline independently reproduced 160 passes in 52.44 seconds. Stage B added Market Intelligence (history, portfolio exposure, reported capital flows and correlations), Risk Command Center, anomaly date filtering and evidence downloads, single-proposal stress editing and downloads, and selectable report indicators and weekly flows. Assistant RASSID now declares 21 native tools, including these analytics and deterministic report generation. The Python services and Gemini tool schemas are shared with the UI. The API-free planner handles explicit supported scopes. The orchestrator stops starting Gemini turns after its time budget, with a per-request client timeout.

| Area | Verified | Remaining limits |
| --- | --- | --- |
| Weekly market share and capital flows | Workbook reconciliation and export lineage | Cumulative flows withheld because the source has no verified measurement interval |
| History, exposures and correlation | Indexed and annual values, HHI, Pearson/Spearman, joint interval alignment, trailing windows, and gaps | HHI is asset-bucket concentration. Monthly and weekly scopes stay distinct. |
| Risk, anomalies and stress | Weekly risk review, monthly archive evidence, sensitivity and existing scenario confirmation tests | Retrospective anomaly scoring needs an eligible older archive. Proposal editing is scoped to simulation requests. |
| Reporting | Verified trend indicator, flow rows, PDF and Assistant RASSID evidence package | Use Financial Reports for PDF. Stress report inputs require prior scenario confirmation. |

Post-change regression: **166 passed, 0 failed, 0 skipped in 147.23 seconds**, including protected hashes and XAI exports. An earlier integration run surfaced a shared-style scope failure and a startup timeout. The new risk screen now uses independent native styling and loads the assessment on demand. Changes include `src/financial_intelligence.py`, `src/intelligence_view.py`, `src/risk_command_view.py`, the existing agent, anomaly, stress and report modules, and `tests/test_financial_intelligence.py`.

## Stage C checkpoint

Added a bilingual Executive Dashboard with current weekly and monthly reporting dates, latest verified weekly net assets, category and exposure snapshots, freshness, a market chart and module shortcuts. Search covers English and French module names and related terms. Navigation activates the existing Streamlit tabs, and the compatible category focus is session-local. The in-app inbox shows actual missing-data events and the current session's generated report. Users can filter and mark notifications read or unread, and navigate to evidence.

Added `src/executive_workspace.py` and `tests/test_executive_workspace.py`. The Explainable AI style scope, source files and protected wire-up are unchanged. Existing module labels and the default FundPulse landing remain in place. Full localization of legacy screens, browser/mobile visual verification, and external or background notifications remain outstanding.

Post-change regression: **168 passed, 0 failed, 0 skipped in 77.41 seconds**, including protection and XAI export checks. An initial run exposed a French notification widget formatter that depended on the active Streamlit script context. The formatter now uses the labels captured when the widget is created.

## Stage D checkpoint

Added a per-session Gemini request budget and 429 cooldown, a 12-turn Assistant RASSID history cap, Windows/Ubuntu CI configuration, and a separate manual AMMC staging workflow. Staging restricts attachments to the official AMMC host, checks basic XLS/XLSX containers, writes content-addressed copies, and atomically publishes a review manifest. Mock failure-path tests preserve the prior manifest and archived bytes. The application never consumes these candidates. The update workflow has no schedule and was not dispatched.

The [production guide](v3_production.md) documents the actual environment checks, and the [demonstration](v3_demonstration.md) walks through real repository data. In one instrumented Windows run, cold weekly load took 6.38 seconds, cold monthly load 0.84 seconds, and a monthly cache hit 0.20 milliseconds. Python-traced peak allocations over the loads were 13.71 MB. A separate API-free sample report and PDF took 0.48 seconds and produced a 51,348-byte PDF. These are local observations, without a controlled startup comparison or process RSS measurement. The shared interpreter fails `pip check` because Pillow 13.0.0 falls outside Streamlit's pin range; no global dependency was changed.

Stage D regression: **171 passed, 0 failed, 0 skipped in 173.50 seconds**, including protected file hashes, original workbook hashes, and Explainable AI exports. No jobs, updates, pushes, or deployments were triggered. Stage E was deferred until the mandatory work is complete.

## Final-completion verification checkpoint

The baseline reproduced **171 passing tests**. The official XLS and XLSX samples both yielded 31 category-metric rows and 136 audited measurements. Cross-referencing the 2,601 raw export rows against the 1,364 financial records identified 1,144 raw metric lines and no broken references. The October 23 overlap differs in 106 fields from the consolidated export, including precision differences. The November 13 attachment adds 31 records. The sample-based promotion and rollback test advanced the active date in an isolated directory to November 13, then restored November 9.

New modules: `src/ammc_weekly.py` and `src/weekly_publication.py`. App data routing, tool and stress provenance, the official downloader, manual workflow, and dependency declaration were updated. Tests were added for both the weekly lifecycle and four-language financial question evidence. [Architecture](v3_architecture.md), [weekly mapping and operations](v3_weekly_ingestion.md), and [AI tool verification](v3_ai_verification.md) document the technical contracts. The protected source, workbook hash manifest and dependency pins were retained.

Fresh Windows Python 3.11.9 resolved Pillow 12.3.0 and passed `pip check`. The live AMMC downloader verified the site through the OS certificate store and built an unapproved 1,395-record candidate from the three default workflow attachments. October 30 and November 9 were duplicate overlaps. November 13 was new. No workspace snapshot was promoted. The previous virtual environment and the global interpreter were left in place. Ubuntu and Community Cloud have not been run here.

Final isolated Windows regression: **181 passed, zero failures and zero skips in 69.76 seconds**. The suite verified Explainable AI wiring, dependency pins and exports, all nine original workbook hashes, application startup, the approved weekly lifecycle and multilingual Assistant RASSID evidence.

## Remaining acceptance checks

- The weekly Cloud transport is implemented as a Git-tracked release manifest and checksummed release artifacts. The next production task is to run Windows/Ubuntu CI after an authorized push, then verify an explicitly approved package on the existing Community Cloud deployment. No schedule is enabled.
- Verify wider AMMC layout variation and extract official publication timestamps before relying on them. The Bank Al-Maghrib portal ingestion adapter remains separate and incomplete.
- Complete localization of unprotected legacy screens and perform desktop, tablet and mobile browser acceptance. AppTest only verifies Streamlit interaction, not browser layout. Full live Gemini and external integration tests were not run.
- Optional watchlists, durable report history and authentication remain deferred pending mandatory acceptance.

## Production acceptance checkpoint

The baseline reproduced 181 passing tests. The acceptance suite returned **182 passed, 0 failed, 0 skipped in 159.14 seconds** on isolated Windows Python. The repository package test verifies local approval, fresh-checkout loading without local storage, audit tamper fallback and rollback. Protected Explainable AI and all nine original workbook hashes still pass. Headless Edge verified four routes at 1440×900, 820×1180, and 390×844, with zero page errors and zero measured horizontal page overflow on Executive Dashboard. Dataset scope labels and cross-version notices appear on unprotected views. The October 23 overlap is fully explained by matching rounding rules in the reviewed export.

See [final acceptance](v3_final_acceptance.md) for the module data map, browser and environment evidence, security findings and exact deployment instructions. No production package, approval, promotion, workflow dispatch, schedule, commit, push or deployment was performed.

Local run: `python -m streamlit run app.py`. Regression command: `python -B -m pytest -q -p no:cacheprovider`. The monthly datasets remain separate.
