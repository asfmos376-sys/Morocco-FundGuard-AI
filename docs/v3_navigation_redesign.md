# Navigation de RASSID AI

Le parcours du 01/12/2026 est décrit dans la [validation RASSID AI](v3_final_acceptance.md). La barre évoquée dans les sections historiques ci-dessous a été remplacée par les libellés français de cette validation.

## Captures RASSID AI

- [Tableau de bord sur ordinateur](rassid-screenshots/01-tableau-de-bord.png)
- [Intelligence financière](rassid-screenshots/02-intelligence-financiere.png)
- [Surveillance des risques](rassid-screenshots/03-surveillance-des-risques.png)
- [Assistant RASSID](rassid-screenshots/04-assistant-rassid.png)
- [Navigation mobile](rassid-screenshots/05-navigation-mobile.png)
- [Tableau de bord sur tablette](rassid-screenshots/06-tableau-de-bord-tablette.png)
- [Tableau de bord sur mobile](rassid-screenshots/07-tableau-de-bord-mobile.png)

## Historique de la navigation V3

## Existing inventory and route map

The prior interface placed 19 modules in a single tab bar and rendered most on every rerun. Executive search provided a second route into the same tabs. Portfolio, flows and correlations overlap with parts of the Market Intelligence view. Scenario Studio already includes the original calculator and the newer stress workflow. Forecast Lab and Predictive Analytics have distinct existing outputs, so both are retained. Risk Radar hands off its selected observation to AI Investigation. Explainable AI consumes the protected SmartFlow context.

| Primary section | Existing modules and new location |
| --- | --- |
| Executive Overview | Executive Dashboard becomes the default Executive Overview. |
| Market Intelligence | FundPulse (old Overview), Market Intelligence (historical trends, portfolio exposure, capital flows and correlations), Performance indices, Subscriptions & redemptions, Portfolio composition |
| Risk & Monitoring | Risk Command Center, SmartFlow, Historical Anomalies, Risk Radar, Explainable AI, AI Investigation Center |
| AI & Simulation | Assistant RASSID, Predictive Analytics, Forecast Lab, Scenario Studio (legacy calculator, what-if and stress tools) |
| Reports & Exports | Financial Reports with existing configuration, current session report and PDF/CSV/JSON exports |
| Data & System | Data Quality Center and Notifications. Dataset status, reconciliation, snapshot inspection and technical documentation are available without public approval or rollback controls. |

Original weekly workbook, approved V3 weekly data and monthly balance-sheet sources remain governed by the prior [data routing audit](v3_final_acceptance.md). The redesigned shell uses the same local models and financial definitions.

## Interaction and design

- The sidebar shows six primary sections. It shows secondary pages only for the selected section. Search remains in a collapsed sidebar control. The selected route alone renders its workspace.
- Legacy market views share their saved compatible report dates and category filters. Market Intelligence and risk monitoring can use the session's category focus. Risk Radar carries its selected observation and dataset version into AI Investigation. The Executive Overview can open actual weekly signals in the same investigation center.
- The Executive Overview has a compact dataset header, four source-grounded cards, one market trend chart, recent statistical alerts and three shortcuts. Large monetary values use compact display units with the full workbook-scale number in the card tooltip.
- Midnight Emerald styling uses deep navy surfaces, emerald highlights and sparing gold branding. Cyan identifies the Copilot conversation and amber marks statistical alerts. Responsive card layout and colors are scoped to the new workspace. Existing Explainable AI styling and protected functions remain intact.
- Explainable AI loads only the SmartFlow context it already depends on. Its associated SmartFlow settings are available in a collapsed panel on the Explainable AI route.

## Verification

The pre-change baseline reproduced **182 passing tests** on isolated Windows Python. The regression suite retains the protected hashes for all nine workbooks, protected source files, app wiring, dependency pins and Explainable AI TXT exports. Navigation tests cover all existing routes, sidebar disclosure, state and alert handoffs.

Reproduce Chromium viewport checks and the five screenshots with the optional Playwright runner:

```powershell
python -B tests/browser_acceptance.py --executable "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe" --screenshots docs/navigation-screenshots
```

## Modified implementation

- `app.py` routes the existing renderers lazily and retains the protected SmartFlow and Explainable AI blocks.
- `src/workspace_navigation.py` implements grouped navigation, breadcrumb, search and shared filter state.
- `src/executive_home.py` implements the landing page and verified signal shortcuts.
- `src/executive_workspace.py` retains reusable search and notifications.
- `src/risk_radar.py` retains compatible selection settings between views.
- The AppTest suite now selects the route under test and verifies the same financial and protected behavior. `tests/test_workspace_navigation.py` and `tests/browser_acceptance.py` exercise the new navigation.

## Final results

The complete post-change suite passed **184 tests in 113.86 seconds**, with zero failures or skips. The protected source, app wiring and dependency hashes matched, including all nine original workbook hashes. Explainable AI export and financial regression checks passed.

Real headless Edge navigated the Executive Overview, Market Intelligence, Risk Command Center and Assistant RASSID at **1440, 768 and 390 CSS pixels**. The mobile run opened and closed the sidebar. All three viewports reported zero page errors and zero horizontal page overflow on return to the homepage. The final local health check responded in 2.344 seconds. The first desktop Overview became visible in 16.172 seconds in that run, followed by 6.579 seconds on tablet and 1.297 seconds on mobile using the same server. These are observations rather than a performance target or a controlled comparison. Browser verification covers these routes and interactions; it does not cover every accessibility or browser configuration.

### Screenshots

1. [Executive Overview](navigation-screenshots/01-executive-overview.png)
2. [Expanded Market Intelligence navigation](navigation-screenshots/02-market-navigation.png)
3. [Risk Command Center](navigation-screenshots/03-risk-command-center.png)
4. [Assistant RASSID](navigation-screenshots/04-fundcopilot.png)
5. [Mobile navigation](navigation-screenshots/05-mobile-navigation.png)

## Midnight Emerald refinement

The final visual pass extends the palette to the unprotected workspaces with dark surfaces, Inter-compatible typography, Material sidebar icons, reduced-motion support, visible keyboard focus and a geometric Moroccan-inspired masthead. The Executive Overview places its action row above the market chart. Market and risk charts and Copilot use shared chart tokens. The weekly risk heatmap uses the existing robust-Z threshold for its color transition. Risk and Copilot controls have English and French labels for the redesigned flows; some legacy content retains its original language. Forecasting, anomaly, risk and reporting renderers are imported only when their routes open.

Theme rules match an on-page marker that is omitted from Explainable AI and SmartFlow. The original statistical and financial engines, source datasets, export contracts and navigation map are unchanged by this refinement.

Final visual refinement verification passed **185 tests in 115.08 seconds**, including the new check that the dark theme marker is absent from Explainable AI and SmartFlow and the existing workbook hashes and protected exports.

The refreshed Edge captures exercised Executive Overview, Market Intelligence, Risk Command Center and Assistant RASSID at 1440, 768 and 390 CSS pixels. All three viewport runs reported zero page errors and zero page overflow on return to the homepage. Copilot’s desktop capture includes a deterministic historical-growth query, financial chart, execution count and opened source evidence. In the final run, the first desktop Overview appeared in 10.734 seconds while the regression suite ran concurrently. An earlier serial run after deferring heavy view imports measured 7.187 seconds. Neither established a five-second cold-load result.

No commit, push, deployment or snapshot approval was performed.
