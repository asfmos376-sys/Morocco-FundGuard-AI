# Assistant RASSID · périmètre de vérification

The registry declares 21 tools. All financial calculations run in Python over the validated weekly and monthly tables and return source references. The namespaces below are also the boundaries for regression review.

| Tool family | Registered tools | Contract and verification |
| --- | --- | --- |
| Coverage and observations | get_data_coverage, get_available_categories, get_available_indicators, get_financial_data | Separate dataset frequency, published keys, bounded dates and source cells or export lines |
| Historical and portfolio analytics | calculate_growth, compare_categories, analyze_asset_composition, calculate_historical_volatility, calculate_market_share, analyze_historical_trend, analyze_portfolio_concentration, calculate_correlations, analyze_capital_flows | Same-basis calculations, missing-value handling, source-compatible holdings, calendar alignment and overlap checks. Flow volume intervals remain unspecified. |
| Archive-based anomaly review | detect_historical_anomalies, get_anomaly_evidence, compare_detection_models | Earlier archive used for scoring, source-vintage evidence and unscored periods kept explicit |
| Hypothetical simulations | simulate_financial_shock, compare_stress_scenarios, calculate_sensitivity | Confirmation before calculation, separated valuation and redemption basis, compatible source checks |
| Artifacts | generate_chart, generate_financial_report | Charts use earlier verified results. Reports link claims to evidence. |

Regression coverage includes API-free market-share questions in English, French, Arabic and Moroccan Darija, exact evidence parity across them, mixed-frequency rejection and prompt-injection rejection. Existing tests exercise mocked multi-step Gemini function calls, rejection of malformed parameters, session quota and cooldown behavior, missing API-key operation, source traceability and output checks. The check was offline with respect to Gemini. The deterministic question grammar remains narrower than unrestricted natural language, and technical configuration and legacy UI text are not fully localized.
