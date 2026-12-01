# Weekly AMMC ingestion and provenance

## Verified releases

| Official attachment | Report date | Normalized rows | Financial cells |
| --- | --- | ---: | ---: |
| STAT_OPCVM_HEBDO_AMMC_23102026_0.xls | 2026-10-23 | 31 | 136 |
| STAT_OPCVM_HEBDO_AMMC_13112026.xlsx | 2026-11-13 | 31 | 136 |

The samples were obtained from the [AMMC statistical publication index](https://www.ammc.ma/fr/publication/donnees-statistiques). The attachment filename identifies the report date. The listing separately records November 27 as the publication date of the November 13 report. Publication timestamps are not extracted by this adapter.

The October release overlaps an existing report and differs in 106 normalized fields, including differences in stored precision. This audit does not establish when AMMC revised a value. Explicit approval is required before a differing overlap replaces those rows in a new snapshot. The November release adds a date and 31 rows.

## Financial mapping

| Published section | Validated table | Records per date | Column interpretation |
| --- | --- | ---: | --- |
| Actif net par catégorie OPCVM | Actif_Net_OPCVM | 7 | Fund count, reported amount, share, weekly, monthly and annual changes |
| Indices de performance | Indices_Performance | 5 | Index level and three published variations. Original category footnote markers retained. |
| Actif total par catégorie de valeurs | Actif_Categorie_Valeurs | 12 | Reported amount, composition share and three published variations |
| Souscriptions et rachats par catégorie OPCVM | Souscriptions_Rachats | 7 | Transposed category volumes from two rows, with independent cell references |

Parts of the published portfolio hierarchy overlap. The portfolio reconciliation uses listed securities, unlisted securities and other assets once each against the published asset total. Net assets and subscriptions/redemptions use the published category totals as their respective benchmarks. Percentages use percentage points; numeric cells formatted as native Excel percentages are scaled accordingly. Blanks and dash placeholders stay missing; zeroes remain numeric. The weekly amount scale and flow interval remain unspecified. A new explicit amount scale, unknown financial row or unsupported layout fails closed for review.

Each release audit retains the raw nonempty cells (values and formats), every mapped measure and Excel cell, the original source filename and hash, reconciliation results, and any before/after differences. The workbook itself remains archived separately in staging. The report-date value comes from the official attachment filename, because the representative worksheets do not expose it as a normal cell.

## Why 2,601 and 1,364 are both correct

The protected consolidated file has 2,601 rows on **Détail intégral**, including headings, empty rows, labels, notes and financial lines. Across 44 dates, the four validated tables contain 1,364 category-metric records and refer back to 1,144 distinct raw lines. All referenced raw lines exist. Flow normalization turns two horizontal source lines per date into seven category records. The other 1,457 raw rows are classified by the workbook as 876 blanks, 176 section headings, 176 column headings, 132 labels, 88 notes and 9 report titles. There are no additional financial line classifications among those unreferenced rows. Those rows remain in the original workbook. This reconciles the repository's row counts and does not establish completeness for unexamined upstream releases.

## Lifecycle and operator commands

```powershell
python -B -m src.official_updates --limit 3
python -B -m src.weekly_publication build
python -B -m src.weekly_publication status
python -B -m src.weekly_publication promote --approve <snapshot-id>
python -B -m src.weekly_publication rollback
```

Download and container checks stage the original bytes by SHA-256. Build validates, reconciles and writes a separate immutable version under `.updates/weekly/snapshots/`. Review its `audit.json` before promotion. Duplicate overlaps leave existing values intact. Promotion verifies the candidate checksum and that it was built from the current active version, then atomically swaps the pointer. Rollback switches back to the previous validated dataset. An isolated smoke test using both official samples advanced the date from 2026-11-09 to 2026-11-13 and restored it successfully. There was no workspace or production promotion. A separate live run of the workflow's three-attachment command classified the October 30 and November 9 reports as duplicates and November 13 as new. The local candidate has 1,395 total records; the active pointer remains at the original baseline.

On the next Streamlit rerun, V3 reporting, Copilot, Market Intelligence, Risk Command Center, the executive workspace, notifications, new stress tests and the quality view read the approved snapshot. The legacy dashboards and protected Explainable AI path continue to use their original weekly input. If an approved snapshot is unavailable, V3 falls back to the original dataset and Data Quality Center displays a warning. The manual workflow builds an artifact for review. It does not schedule updates, promote snapshots, or deploy. The [final acceptance guide](v3_final_acceptance.md) describes the durable repository release package and manual rollback; live Cloud verification remains open.
