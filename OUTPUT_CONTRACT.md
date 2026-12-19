# Input-to-output contract

The pipeline processes source files into source-specific outputs. It keeps the source grain and units clear; electricity curves, daily indices, hourly generation/price series, and commodity derivatives are not merged into one fact table.

| Input | Processing | Output | Expected grain |
|---|---|---|---|
| `data/raw/hupx/*.xml` | Dedicated Python ETL reads delivery day and each purchase/sell point; retain the source time-step ID and market time zone. | `data/processed/hupx/curve_points.csv` and SQLite `hupx_curve_points` | One row per HUPX buy/sell curve point. Columns: `source_file`, `delivery_date`, `time_step_id`, `delivery_hour`, `timezone`, `side`, `price_eur_mwh`, `volume_mwh`. |
| `data/raw/hupx/*.xml` | Feed-specific Saxon XSLT 2.0 transforms source XML to GDMX and checks required model/profile/aggregatedCurve/agg structures. | `data/processed/xslt_gdmx/*.gdmx.xml` and `reports/xml_workflow.json` | One transformed GDMX output and validation result per HUPX input. |
| `data/reference/hupx_gdmx/*.xml` | Check GDMX root, models, profiles, curves, and aggregate points. | `data/processed/reference_validation.csv` and SQLite `reference_outputs` | One validation row per reference file, linked to its source XML. |
| `data/raw/polpx/*.csv` | Dedicated Python CSV ETL parses the daily index section and the hourly contract section; preserves delivery date, session, interval label, PLN/MWh, and MWh. | `data/processed/polpx/indices.csv`, `hourly.csv`; SQLite `polpx_indices`, `polpx_hourly` | One row per index observation and one row per interval/session. |
| `data/reference/polpx_gdmx/*.xml` | Check GDMX root and populated model/profile structures. | `reference_validation.csv` and SQLite `reference_outputs` | One validation row per reference file. |
| `data/raw/entsoe/*.csv` | Dedicated Python CSV ETL validates required keys; preserves all input columns in the wide export; loads query fields separately to SQLite. | `data/processed/entsoe/<source-name>_wide.csv`, `hourly.csv`, and SQLite `entsoe_hourly` | Wide export: one row per original row with every source column. SQL/compact CSV: one row per hour/area, with timestamp, area, price, source file, and source row. |
| `data/raw/derivatives/*.csv` | Dedicated parser reads pipe-delimited daily contract statistics. | `data/processed/derivatives/trading_stats.csv` and SQLite `derivative_stats` | One row per product/contract record; prices and activity measures remain separate from power-market tables. |
| `data/reference/derivatives_gdmx/*.xml` | Compare converted XML header and line counts with the source CSV. | `reference_validation.csv` and SQLite `reference_outputs` | One reconciliation row per XML conversion. |
| `data/issues/*.json` | Read observed error, gate decision, manual recovery evidence, and root-cause certainty. | `data/processed/issue_cases.csv`, SQLite `issue_cases`, and `reports/incident_gate_replay.json` | One case row per issue key. Manual success is recorded only when evidence says success and model/profile counts are present. |
| `data/inbox/<issue-key>/*` | Profile an unfamiliar attachment before choosing or implementing a parser. | `reports/profiles/<issue-key>_<file-stem>.json` | Structure only: format, primary/secondary headers or XML elements, row-width patterns, inferred types, counts, and blank rates; no sample values. |
| `data/fixtures/hupx_empty_model_output.xml` | Run the local empty-model publish check. | `reports/incident_gate_replay.json` | One synthetic gate result: block publication when model/profile counts are zero. |
| `data/local_xslt/hupx/*.xsl` | Run the HUPX XML-to-GDMX transformation using Saxon; validate result structure. | `data/processed/xslt_gdmx/` and `reports/xml_workflow.json` | One transformed file and check result per input. |
| `data/raw/polpx/*.csv` | Run the supplied POLPX CSV-to-XML XSLT and validate its generic XML structure; separately parse the market-specific CSV sections with Python. | `data/processed/polpx/xslt_xml/*.xml`, `data/processed/polpx/indices.csv`, `hourly.csv`, and `reports/polpx_xslt.json`. | One intermediate XML and one XSLT report per input; the curated tables retain index/session grain. |

## Run-level outputs

- `data/processed/market_data.sqlite3`: queryable source tables, file manifest, quality issues, reference checks, and Jira cases.
- `data/processed/file_manifest.csv`: one row per raw file, with feed, byte size, SHA-256, status, and loaded record count.
- `data/processed/quality_issues.csv`: warnings/errors with a named rule and detail.
- `reports/summary.json`: total files, per-feed counts, output status, quality counts, and wide exports.
- `reports/workflow_status.json`: combined Docker run result and per-feed status.
- Local Django dashboard: displays feed-level ETL status, HUPX XSLT checks, run counts, file statuses, quality issues, and Jira recovery evidence.

## Other archive files

- Duplicate copies of the three HUPX raw XML files in the Jira attachment ZIP are not loaded a second time.
- The two `MyInternFolder` ZIPs contain the same-shaped CSV-to-XML workflow assets and derivative sample. The derivative sample is ingested once; the XSLT is kept as a reference.
- The supplied PowerPulse source tree is project code, not an input dataset for this batch pipeline. Its three-file HUPX replay is superseded here by folder discovery across the supplied feeds.
- The internship PDF and Jira screenshots are evidence/context, not tabular market inputs. The HUPX incident and manual recovery evidence are captured in `data/issues/TRXSLT-1254.json`.
- Batch scripts that target internal servers are not copied or executed. The local project uses its own Python runner and contains no company credentials.

## Current sample result

The supplied bundle produces 20 raw inputs, 19 reference checks, 108,270 HUPX curve points, 90 POLPX index rows, 1,089 POLPX hourly session rows, 301,391 ENTSO-E rows, and 3,616 derivatives rows. The ENTSO-E wide export retains all 39 input columns. Twenty-two blank prices are retained and reported as a warning.
