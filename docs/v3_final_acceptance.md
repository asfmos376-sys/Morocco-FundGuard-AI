# RASSID AI · Validation et mise en production

## Refonte RASSID AI · 01/12/2026

| Espace | Parcours et fonctionnalités |
| --- | --- |
| Tableau de bord | Quatre indicateurs et une courbe issus du jeu hebdomadaire actif, avec raccourcis vers le marché, la surveillance et l’assistant. |
| Intelligence financière | Le marché donne accès à la vue détaillée du classeur original. L’historique et les corrélations ouvrent directement les analyses existantes. Les flux et portefeuilles proposent aussi les analyses approfondies dans leurs sections respectives. |
| Risques et surveillance | Le centre ouvre le radar de risque et la détection historique. Une observation du radar ou de l’accueil peut alimenter une note d’investigation. Le parcours de surveillance des flux donne accès aux réglages SmartFlow. |
| IA et simulations | L’Assistant RASSID exploite les outils financiers existants. L’analyse prédictive donne accès au laboratoire de prévision. Le laboratoire de scénarios et les tests de résistance disposent chacun de leur entrée. |
| Rapports et exports | Le générateur et la configuration utilisent les mêmes contrôles. La rubrique Téléchargements retrouve le dernier rapport validé de la session. |
| Données et système | Inventaire, empreintes des sources, versions approuvées, audit de réconciliation et journal des mises à jour. Les notifications de session restent accessibles depuis l’historique. |

Les montants hebdomadaires suivent l’échelle du classeur d’origine, dont la devise n’est pas précisée. Les nombres, pourcentages et dates de l’accueil sont affichés selon la convention française. Les exports machine conservent leurs conventions et schémas.

Les libellés, résultats et exports internes de l’IA explicable ainsi que l’interface SmartFlow utilisée par ce parcours sont couverts par le contrat de protection. La navigation externe propose les libellés français. Des libellés techniques issus des données ou des résultats de modèles restent en anglais dans certaines vues avancées. Les textes générés par l’assistant suivent la langue de la question.

### Régression et intégrité

- Commit de référence `6ce6288` extrait dans un répertoire isolé avec les fins de ligne des CSV d’origine. **182 tests réussis**.
- Version RASSID AI dans le dépôt de travail. **189 tests réussis**, y compris le parcours de l’assistant en français, la navigation, les filtres et les exports protégés.
- Les empreintes SHA-256 des **sept fichiers source protégés et des neuf classeurs originaux** concordent avec le manifeste. La suite vérifie aussi le code de raccordement de l’IA explicable, les dépendances protégées et le cycle des publications approuvées.
- La vérification navigateur utilise le mode local. Les tests de Gemini et de gestion des quotas utilisent des réponses simulées.

### Vérification dans Edge

Le parcours automatisé a ouvert le tableau de bord, le marché, le centre de surveillance et l’Assistant RASSID à 1 440, 768 et 390 pixels CSS. Il a vérifié le titre, le favicon et l’affichage du logo. L’essai n’a relevé aucune erreur JavaScript ni aucun débordement horizontal sur l’accueil. L’essai de l’assistant a exécuté une question en mode local et affiché son graphique et ses sources.

[Scénario de démonstration](v3_demonstration.md) · [Captures des trois formats d’écran](v3_navigation_redesign.md#captures-rassid-ai)

## Point de contrôle de production V3

## Release status

This checkpoint adds an explicit Git-distributed weekly release package, per-view dataset badges, an overlap audit, and a browser smoke runner. No operational snapshot was bundled, approved or promoted. No Git or workflow write, deployment, or schedule was executed.

### Data used by each view

| View | Data used |
| --- | --- |
| Overview, Performance indices, Subscriptions & redemptions, Portfolio composition | Original weekly workbook, with the selected report dates and published category units |
| SmartFlow and Explainable AI | Protected original weekly inputs, logic, interface and export |
| Predictive Analytics, Risk Radar, AI Investigation Center, Forecast Lab | Original weekly workbook. Investigation inherits the Risk Radar selection. |
| Scenario Studio | Original weekly workbook in the legacy calculator. Approved V3 weekly data for hypothetical redemption; monthly balance sheets for hypothetical valuation. |
| Historical Anomalies | Canonical monthly balance sheets and the earlier monthly revision archive |
| Assistant RASSID, Financial Reports, Market Intelligence, Risk Command Center | Approved weekly package or original weekly fallback, plus separate monthly data where supported |
| Executive Dashboard, Data Quality Center, Notifications | Current V3 weekly source and separate monthly inventory where available |

Unprotected views show source, version, frequency, latest dataset observation and status. Versions are abbreviated in the view and the underlying source reference remains in the evidence. A weekly cross-version notice appears when V3 uses an approved version and legacy screens still use the baseline. Date and category selections can narrow displayed observations. Prior exported reports retain their own evidence.

The current baseline is 1,364 weekly rows over 44 dates from 2026-01-02 to 2026-11-09, and 25,843 monthly observations through August 2026 with category-dependent starts in January 2005 or December 2011. The baseline contains four missing weekly portfolio values and 177 historical monthly revisions. The unapproved 1,395-record candidate reaches 2026-11-13. The two counts of 2,601 raw rows and 1,364 financial records describe different grains. See the [weekly ingestion audit](v3_weekly_ingestion.md).

### October 23 overlap

The [cell-linked overlap review](v3_overlap_2026-10-23.csv) compares the official October 23 XLS with the consolidated export. All **106** differences match a rounding rule: 95 match two decimal places and 11 holdings amounts match rounding to whole units. Zero reviewed differences were classified as numerical representation differences, confirmed historical revisions, mapping errors or unresolved discrepancies. This is evidence of a matching rounding relationship, with no earlier byte-identical official release available for a publication revision comparison. The candidate was left unapproved.

## Durable Cloud distribution and rollback

The Cloud runtime optionally loads `data/weekly_releases/release.json` from its checked-out Git revision. The manifest contains the active and previous IDs, plus SHA-256 values for each `weekly.xlsx` and `audit.json`. The runtime enforces the ID and checksum schema, confines file paths to their version directories, verifies both files before loading and falls back to the original workbook with a warning if the active package fails. CI validates both targets. Git history is the durable approval record. The audit travels alongside the data. Cloud requires no mutable `.updates` directory or network fetch at runtime.

Run these commands locally in a clean Python 3.11 environment:

```powershell
python -m pip install -r requirements-dev.txt
python -m pip check
python -B -m pytest -q -p no:cacheprovider
python -m streamlit run app.py
```

When an authorized operator has reviewed the candidate, locally promote its exact ID using the operator commands in the ingestion guide. Then run:

```powershell
python -B -m src.weekly_distribution bundle --expect <locally-approved-id>
python -B -m src.weekly_distribution verify
```

Review the manifest and both target directories. Manually commit the package with the reviewed data in a snapshot-only commit and push to the existing Community Cloud deployment branch. Keep the entry point at `app.py` alongside `requirements.txt`, use Python 3.11, and retain all shipped financial assets from the repository. Confirm the live Data Quality Center version and verify API-free flows with Gemini off. Community Cloud configuration is documented in the [official dependency guide](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/app-dependencies).

For rollback, revert the snapshot-only commit on the deployment branch after reviewing the prior data, or use local `python -B -m src.weekly_publication rollback` and bundle the resulting exact ID, including `baseline` when applicable. Verify before manually pushing. A release package already at baseline requires no workbook files for that target. The fallback and rollback were exercised in isolated test directories.

## Verification and security

- Windows Python 3.11.9 and isolated dependency resolution with Pillow 12.3.0 passed `pip check`. No actual Linux runner was available. The Ubuntu CI configuration includes dependency checks, package verification, the full suite and a loopback health endpoint smoke step. Cloud deployment and live verification remain pending.
- A Gemini key is present in the ignored secure configuration. The repository's free-tier confirmation flag is off, so the live API was not called. Mocked function calling, quotas, invalid arguments, missing data, prompt injection and key-free fallback are covered by the existing suite. Four-language market-share questions are compared with deterministic evidence. See [AI verification](v3_ai_verification.md).
- The local ignore rules cover Streamlit secrets, environment files and staging. A filename-only Git search for common key formats produced no matches in HEAD or reachable history. This was a limited pattern check. The secret values were neither printed nor copied.
- The existing allowlist, six-step orchestration cap, session budget, cooldown and scenario confirmation remain enforced. Official intake keeps same-host HTTPS, system certificate validation, bounded attachment sizes, and financial reconciliation. Repository distribution checks checksums before using a cached loaded snapshot. Session state remains separate, and the packaged data are public.
- Final isolated Windows suite: **182 passed, zero failures and zero skips in 159.14 seconds**. The 181-test baseline also reproduced. The suite retained Explainable AI export fidelity, the protected source and dependency checks, all nine Excel hashes, financial calculations, report/PDF generation, Assistant RASSID and the local and repository snapshot lifecycle.
- Real headless Chromium/Edge with Playwright navigated Overview, Data Quality Center, Financial Reports and Executive Dashboard. The desktop 1440×900, tablet 820×1180 and emulated mobile 390×844 runs had zero page errors and zero horizontal page overflow measured at Executive Dashboard. This covers the tested routes and viewports rather than a full accessibility review.
- In the final browser run, loopback Streamlit health responded in 2.328 s. Overview became visible in 6.438 s on the first desktop session and in 0.875 s and 1.062 s on subsequent tablet and mobile sessions on the same server. The server process holding the loopback listener had a 235,573,248-byte working set after navigation. These measurements are local observations.

Reproduce the optional browser run after installing Playwright in the verification environment:

```powershell
python -m pip install playwright
python -B tests/browser_acceptance.py --executable "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe"
```

## Remaining acceptance checks

- [x] Dataset versions distinguished and rounding audit recorded
- [x] Durable repository packaging and rollback implemented and tested locally
- [ ] Real Linux CI and existing Community Cloud release verified
- [ ] Live Gemini verified with owner-confirmed free-tier configuration
- [x] Real browser navigation checks at desktop, tablet and emulated mobile sizes
- [ ] Full French translation of unprotected legacy controls and expanded browser interaction/accessibility coverage
- [ ] Wider upstream document-layout and publication-date extraction coverage

No optional SaaS features were added.
