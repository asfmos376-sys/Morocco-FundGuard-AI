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

The shared Windows environment currently reports Pillow 13.0.0, which falls outside Streamlit's declared `>=7.1.0,<13` range. It also reports a stale Pillow 12.3 metadata entry. Leave the shared environment alone and verify fresh resolution through CI or an isolated environment. Local app tests in the shared environment do not establish Linux or Cloud compatibility.

## AI and performance boundaries

The Streamlit session applies a local budget of 12 Gemini SDK requests per 60 seconds, including orchestration rounds, with a 60-second cooldown after a provider 429. Provider limits can differ. FundCopilot retains the most recent 12 turns. Workbook mode, validated deterministic tools, manual scenarios and reporting remain available after the local budget is exhausted. Programmatic calls can supply their own session budget.

Monthly canonical data is cached by file modification time. The monthly anomaly engine retains its existing archive-aware cache. Market analysis and risk assessments load when requested. The Executive Dashboard and Notifications render when selected; existing protected views keep their established rendering path.

## Official data staging

The [AMMC statistical publication index](https://www.ammc.ma/fr/publication/donnees-statistiques) lists individual OPCVM weekly attachments in XLS and XLSX. The [national open-data index](https://www.data.gov.ma/data/fr/dataset/?groups=finance&tags=OPCVM&tags=compte+patrimoine) lists Bank Al-Maghrib patrimony datasets. The monthly portal resource-download adapter is pending.

An authorized repository operator can run the manual GitHub workflow or execute locally:

```text
python -B -m src.official_updates --limit 3
```

The AMMC adapter restricts discovery to recognized weekly attachments on the same HTTPS host, caps streamed bytes, checks basic XLS or XLSX container structure, and stages SHA-256-addressed files separately under `.updates/ammc/`. It commits the batch manifest atomically after successful staging. A failed fetch or invalid attachment leaves the last successful manifest available. The workflow stages candidates and publishes an Actions artifact for review.

The application does not read these candidates. The staging step does not validate financial sheet mappings, measurement periods or normalization and has no promotion path. Scheduling remains disabled. Before enabling updates, obtain representative official XLS and XLSX files, verify mappings into the four validated financial tables, retain publication provenance, add release comparison and rollback tests, and choose a separately versioned candidate dataset for explicit promotion.
