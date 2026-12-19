from __future__ import annotations

import csv
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from market_pipeline.pipeline import run_pipeline  # noqa: E402


def read_csv(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def main() -> int:
    summary = run_pipeline(ROOT)
    xslt_run = subprocess.run(
        [sys.executable, str(ROOT / "run_xml_workflow.py")],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    if xslt_run.stdout:
        print(xslt_run.stdout)
    if xslt_run.stderr:
        print(xslt_run.stderr, file=sys.stderr)

    polpx_xslt_run = subprocess.run(
        [sys.executable, str(ROOT / "run_polpx_xslt.py")],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    if polpx_xslt_run.stdout:
        print(polpx_xslt_run.stdout)
    if polpx_xslt_run.stderr:
        print(polpx_xslt_run.stderr, file=sys.stderr)

    report_path = ROOT / "reports" / "xml_workflow.json"
    try:
        xslt_report = json.loads(report_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        xslt_report = {"status": "REPORT_MISSING", "results": []}
    try:
        polpx_xslt_report = json.loads((ROOT / "reports/polpx_xslt.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        polpx_xslt_report = {"status": "REPORT_MISSING", "results": []}

    manifest = read_csv(ROOT / "data/processed/file_manifest.csv")
    references = read_csv(ROOT / "data/processed/reference_validation.csv")
    by_feed: dict[str, list[dict[str, str]]] = {}
    for row in manifest:
        by_feed.setdefault(row.get("source_type", "UNKNOWN"), []).append(row)
    reference_counts: dict[str, int] = {}
    for row in references:
        ref_type = row.get("format", "UNKNOWN")
        reference_counts[ref_type] = reference_counts.get(ref_type, 0) + 1

    def feed_state(rows: list[dict[str, str]]) -> str:
        if not rows:
            return "NO_INPUT"
        return "COMPLETED" if all(x.get("status") == "COMPLETED" for x in rows) else "CHECK_MANIFEST"

    records = summary.get("source_record_counts", {})
    feeds = {
        "HUPX": {
            "input_folder": "data/raw/hupx",
            "input_files": len(by_feed.get("HUPX_XML", [])),
            "etl_status": feed_state(by_feed.get("HUPX_XML", [])),
            "etl_rows": records.get("hupx_curve_points", 0),
            "xslt_status": xslt_report.get("status", "UNKNOWN"),
            "xslt_outputs": len(xslt_report.get("results", [])),
            "output_folder": "data/processed/hupx and data/processed/xslt_gdmx",
        },
        "POLPX": {
            "input_folder": "data/raw/polpx",
            "input_files": len(by_feed.get("POLPX_CSV", [])),
            "etl_status": feed_state(by_feed.get("POLPX_CSV", [])),
            "indices_rows": records.get("polpx_indices", 0),
            "hourly_rows": records.get("polpx_hourly", 0),
            "reference_outputs_checked": reference_counts.get("POLPX_GDMX", 0),
            "xslt_status": polpx_xslt_report.get("status", "UNKNOWN"),
            "xslt_outputs": len(polpx_xslt_report.get("results", [])),
            "output_folder": "data/processed/polpx",
        },
        "ENTSO-E": {
            "input_folder": "data/raw/entsoe",
            "input_files": len(by_feed.get("ENTSOE_CSV", [])),
            "etl_status": feed_state(by_feed.get("ENTSOE_CSV", [])),
            "etl_rows": records.get("entsoe_hourly", 0),
            "quality_warnings": sum(1 for x in read_csv(ROOT / "data/processed/quality_issues.csv") if x.get("file_name", "").startswith("entsoe")),
            "output_folder": "data/processed/entsoe",
        },
        "Derivatives": {
            "input_folder": "data/raw/derivatives",
            "input_files": len(by_feed.get("DERIVATIVE_CSV", [])),
            "etl_status": feed_state(by_feed.get("DERIVATIVE_CSV", [])),
            "etl_rows": records.get("derivative_stats", 0),
            "reference_outputs_checked": reference_counts.get("CSV_XML_REFERENCE", 0),
            "output_folder": "data/processed/derivatives",
        },
    }
    core_feeds = ("HUPX", "POLPX", "ENTSO-E")
    core_complete = all(feeds[name]["etl_status"] == "COMPLETED" for name in core_feeds)
    derivatives_ok = feeds["Derivatives"]["etl_status"] in {"COMPLETED", "NO_INPUT"}
    overall = "COMPLETED" if (
        summary.get("status") == "COMPLETED"
        and xslt_report.get("status") == "COMPLETED"
        and polpx_xslt_report.get("status") in {"COMPLETED", "NO_INPUT"}
        and core_complete
        and derivatives_ok
    ) else "COMPLETED_WITH_ISSUES"
    combined = {
        "project": "Market Data Transformation Pipeline",
        "status": overall,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "feed_workflows": feeds,
        "quality_issue_count": summary.get("quality_issue_count", 0),
        "pipeline_summary": "reports/summary.json",
        "hupx_xslt_report": "reports/xml_workflow.json",
        "polpx_xslt_report": "reports/polpx_xslt.json",
        "note": "HUPX uses Saxon XML-to-GDMX plus Python ETL. POLPX runs its supplied CSV-to-XML XSLT and its dedicated Python market ETL. ENTSO-E CSV uses its dedicated Python ETL; no ENTSO-E XSLT was supplied because its source is CSV.",
    }
    report_dir = ROOT / "reports"
    report_dir.mkdir(exist_ok=True)
    (report_dir / "workflow_status.json").write_text(json.dumps(combined, indent=2), encoding="utf-8")
    print(f"Combined workflow status: {overall}")
    print(f"Per-feed workflow report: {report_dir / 'workflow_status.json'}")
    # A completed batch with quality/XSLT issues should still bring up the
    # dashboard so the user can inspect and triage the report.
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
