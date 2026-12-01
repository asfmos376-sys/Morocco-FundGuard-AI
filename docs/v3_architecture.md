# V3 architecture and user workflow

- The original workbook and protected Explainable AI path remain the immutable baseline.
- The AMMC adapter discovers and stages approved-layout weekly candidates. The normalizer maps financial measurements and reconciles each report. The publication CLI controls immutable snapshot promotion and rollback.
- V3 screens resolve the current approved weekly pointer once per app rerun and fall back to original validated tables when unavailable. The monthly pipeline and archives remain separate.
- Assistant RASSID tools run Python calculations and use Gemini for tool selection. Stress requires user confirmation, and financial reports validate executive summaries against local evidence.
- Open **Executive Dashboard** to navigate. Review data coverage and the active version in **Data Quality Center**, analyze trends and risk, confirm scenario parameters in **Scenario Studio**, and export a report in **Financial Reports**.

See the [weekly data dictionary and operations](v3_weekly_ingestion.md), [production guide](v3_production.md) and [demonstration](v3_demonstration.md).
