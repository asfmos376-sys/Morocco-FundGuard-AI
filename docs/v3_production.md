# V3 production operations

## Local and CI verification

Use Python 3.11. Install the repository dependencies in a clean virtual environment, then run:

```text
python -m pip install -r requirements-dev.txt
python -m pip check
python -B -m pytest -q -p no:cacheprovider
python -m streamlit run app.py
```

The CI workflow is read-only with respect to GitHub repository contents. It runs dependency resolution, package checks, regression tests, financial fixture checks and the Explainable AI and workbook hash tests on Windows and Ubuntu. It needs no model credentials. No CI run or Cloud deployment has been initiated from this checkout.

The shared Windows environment reported Pillow 13.0.0 and stale metadata, which caused its dependency check to fail. A fresh isolated Windows Python 3.11.9 environment resolved Pillow 12.3.0 and passed `pip check`. No global package or protected dependency pin was changed. Ubuntu and Community Cloud execution have not been verified; Windows reports that WSL is not installed.

## AI and performance boundaries

The Streamlit session applies a local budget of 12 Gemini SDK requests per 60 seconds, including orchestration rounds, with a 60-second cooldown after a provider 429. Provider limits can differ. Assistant RASSID retains the most recent 12 turns. Workbook mode, validated deterministic tools, manual scenarios and reporting remain available after the local budget is exhausted. Programmatic calls can supply their own session budget.

Monthly canonical data is cached by file modification time. The monthly anomaly engine retains its existing archive-aware cache. Market analysis and risk assessments load when requested. The Executive Dashboard and Notifications render when selected; existing protected views keep their established rendering path.

## Official data staging

The [AMMC statistical publication index](https://www.ammc.ma/fr/publication/donnees-statistiques) lists individual OPCVM weekly attachments in XLS and XLSX. The [national open-data index](https://www.data.gov.ma/data/fr/dataset/?groups=finance&tags=OPCVM&tags=compte+patrimoine) lists Bank Al-Maghrib patrimony datasets. The monthly portal resource-download adapter is pending.

An authorized repository operator can run the manual GitHub workflow or execute locally:

```text
python -B -m src.official_updates --limit 3
```

The AMMC adapter restricts discovery to recognized weekly attachments on the same HTTPS host, caps streamed bytes, checks basic XLS or XLSX container structure, and stages SHA-256-addressed files separately under `.updates/ammc/`. It commits the batch manifest atomically after successful staging. A failed fetch or invalid attachment leaves the last successful manifest available. The workflow stages candidates and publishes an Actions artifact for review.

The manual workflow now also builds an immutable, reconciled candidate. An authorized operator can review its audit, approve a snapshot ID and roll back as described in the [weekly operations guide](v3_weekly_ingestion.md). Raw XLS and XLSX samples were verified locally. Scheduling remains disabled. The repository-backed Cloud bundle and its rollback are documented in [final acceptance](v3_final_acceptance.md). A live Cloud release and source publication-date extraction remain open.
