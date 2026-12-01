# Historical OPCVM workbook audit

All 16 worksheets in the eight workbooks were examined. The four 2023 workbooks each have a populated `Feuil1` and empty `Feuil2` and `Feuil3` sheets. The 2026 workbooks each have one populated sheet. The following table shows the actual Excel header dates, including their day values.

| Source workbook | Populated sheet | Date headers | First header | Last header | Indicator rows | Observations |
| --- | --- | ---: | --- | --- | ---: | ---: |
| 25-compte-de-patrimoine-des-opcvm-autres-que-monetaires-janv-2005-sept-2023.xlsx | Feuil1 | 225 | 2005-01-01 | 2023-09-25 | 32 | 7,200 |
| 26-compte-de-patrimoine-des-opcvm-obligations-dec-2011-sept-2023.xlsx | Feuil1 | 142 | 2011-12-01 | 2023-09-25 | 34 | 4,828 |
| 27-compte-de-patrimoine-des-opcvm-actions-dec-2011-sept-2023.xlsx | Feuil1 | 142 | 2011-12-01 | 2023-09-25 | 34 | 4,828 |
| 28-compte-de-patrimoine-des-opcvm-diversifies-dec-2011-sept-2023.xlsx | Feuil1 | 142 | 2011-12-01 | 2023-09-25 | 31 | 4,402 |
| compte-de-patrimoine-des-opcvm-actions_aout-2026.xlsx | ComptePatrimoineOPCVMActions | 177 | 2011-12-01 | 2026-08-02 | 34 | 6,018 |
| compte-de-patrimoine-des-opcvm-autres-que-monetaires_aout-2026.xlsx | ComptePatrimoineOPCVMAutresMoné | 260 | 2005-01-01 | 2026-08-01 | 32 | 8,320 |
| compte-de-patrimoine-des-opcvm-diversifies_aout-2026.xlsx | ComptePatrimoineOPCVMDivers (with a trailing space) | 177 | 2011-12-01 | 2026-08-01 | 31 | 5,487 |
| compte-de-patrimoine-des-opcvm-obligations_aout-2026.xlsx | ComptePatrimoineOPCVMObligatoir | 177 | 2011-12-01 | 2026-08-01 | 34 | 6,018 |

Every populated sheet has one date column per month across its coverage, with zero missing or duplicate months. The two editions sometimes use different day values for the same month. All 47,101 observation cells contain numeric constants. No blank observation cells, invalid values, formulas, or formula caches were found. All workbook unit labels read `Encours en MDH`.

## Overlap and revisions

The canonical dataset has 25,843 unique monthly observations. The two editions share 21,258 keys, with 21,081 exact numeric duplicates and 177 revisions. August 2026 extends September 2023 by 35 months in every category, adding 4,585 observations. All overlapping rows matched on category, financial path and units. No same-vintage conflicts or unmatched overlap indicators were found. The revisions ledger retains all 47,101 original cells.

| Category | Revisions | Reporting months |
| --- | ---: | --- |
| Autres que monétaires | 57 | September 2019 and September 2023 |
| Obligations | 56 | September 2019 and September 2023 |
| Actions | 33 | September 2023 |
| Diversifiés | 31 | September 2023 |

## Financial checks

Actif includes deposits, credits, debt securities, fund securities, equities and other assets. Passif includes issued shares and units by holder sector, financial-sector borrowings and other liabilities. The source-defined hierarchy preserves instrument, sector and repo breakdowns, including differences in which rows are published by category.

Checks were applied independently to each workbook and date column. The pipeline compares Actif and Passif and compares each displayed parent with the sum of its immediate displayed children. It reports absolute residuals greater than 0.01 MDH (10,000 MAD). Both root-to-component checks and Actif-to-Passif checks passed for all 1,442 workbook-month columns. Five lower-level indicator paths accounted for the 2,599 subtotal differences. The amounts remain as published, since the workbook does not establish whether each displayed breakdown is exhaustive.

| Published subtotal | Flags across both editions | Largest absolute residual (MDH) |
| --- | ---: | ---: |
| Actif / Crédits | 76 | 4,466.93 |
| Actif / Titres autres qu’actions | 138 | 133.34 |
| Actif / Titres d’OPCVM | 448 | 316.97 |
| Actif / Actions | 554 | 2,604.94 |
| Passif / Emprunts auprès des sociétés financières | 1,383 | 14,468.88 |

## Boundary with the weekly workbook

The weekly workbook covers January 2 through November 9, 2026. Its net assets measure and the historical Actif balance sheet total represent different financial concepts. The weekly holdings table also publishes an Actif total, but the workbook does not establish equivalent fund coverage and period boundaries for a reconciliation with these releases. The historical Obligations definition does not document a mapping to the weekly CT and MLT buckets. The historical non-monetary aggregate overlaps its subgroups and cannot be safely added to them. These gaps leave the weekly and monthly datasets independent. The vintage labels identify the edition months from the supplied filenames. The workbooks do not provide an explanation for individual revisions or historical header day conventions.
