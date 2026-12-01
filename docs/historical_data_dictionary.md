# Historical OPCVM data dictionary

Run from the repository root on Windows or Linux:

```console
python -m src.historical_opcvm
```

The default input is `data/opa` and the default output is `data/processed`. Both defaults resolve from the module location. Use `--source-dir` and `--output-dir` to override them. CSVs are UTF-8 with one header row and LF line endings.

| Field | Meaning |
| --- | --- |
| date | ISO first day of the reporting month. Use it as a month identifier. |
| frequency | `monthly`. The values are published stocks (encours). |
| fund_category | Published fund population, standardized to Autres que monétaires, Obligations, Actions or Diversifiés. |
| category_scope | `aggregate` for Autres que monétaires and `subgroup` for the other three populations. The source set does not establish an exhaustive partition of the aggregate. |
| balance_sheet_side | `assets` for Actif and `liabilities` for Passif. Passif includes issued fund shares and units. |
| indicator | Case-folded, accent-stripped French row label with standardized whitespace. |
| original_indicator | Original French label with workbook whitespace preserved. |
| indicator_path | Slash-delimited path beginning with `actif` or `passif`. The path distinguishes identical labels in different sections. |
| parent_indicator | Full path of the immediate published parent. Empty on balance sheet roots. |
| value | Native numeric amount in MDH. An empty cell represents a missing or invalid value. Published zero is preserved. |
| unit, currency | `MDH` (millions of Moroccan dirhams) and ISO currency code `MAD`. To express an amount in dirhams, multiply by 1,000,000. |
| value_status | `numeric`, `blank`, `invalid_value`, `formula_cached` or `formula_without_cache`. |
| source_file, source_sheet | Workbook basename under `data/opa` and exact worksheet name. |
| source_cell, source_label_cell, source_date_cell | A1 references for the amount, raw label and date header. |
| source_date | ISO date from the Excel header, including its original day. |
| source_vintage | Release month from the filename, `2023-09` or `2026-08`. |
| source_formula, source_raw_value | Original formula if present and the raw amount or cached value where available. Excel formulas are never recalculated by the pipeline. |

`historical_opcvm.csv` has at most one selected row per date, frequency, fund category, indicator path, unit and currency. Hierarchy follows the source label indentation with each balance sheet side as a root. Published subtotal rows and their displayed components coexist. Use one appropriate hierarchy level when aggregating.

`historical_revisions.csv` is the full observation ledger. `is_canonical` marks the selected row. `comparison` distinguishes single-source observations, selected overlap rows, exact duplicates, revisions, overlaps with missing values, unmatched indicators and same-vintage conflicts. Exact duplicates use numeric equality at extracted precision. The newest compatible edition supplies the canonical cell, including a missing cell if one is published. Unmatched indicators retain their original edition and are logged. Conflicting latest cells remain in the audit with no selected row. Incompatible currency or unit series remain distinct and are logged.

`historical_data_quality.csv` contains workbook fingerprints, sheet inventories, empty sheets and cell-level findings. The `detail` field includes inventory counts or residual and component references for financial checks. See [the historical audit](historical_data_audit.md) for the results on these files.
