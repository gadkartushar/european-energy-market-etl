import csv
import itertools
import json
from pathlib import Path

from django.http import HttpResponse
from django.shortcuts import render

ROOT = Path(__file__).resolve().parent.parent


def index(request):
    report_path = ROOT / "reports" / "summary.json"
    if not report_path.exists():
        return render(request, "dashboard.html", {"summary": None, "workflow": None, "xslt": None, "polpx_xslt": None, "issues": [], "files": [], "jira_cases": [], "previews": []})
    summary = json.loads(report_path.read_text(encoding="utf-8"))
    workflow_path = ROOT / "reports" / "workflow_status.json"
    xslt_path = ROOT / "reports" / "xml_workflow.json"
    polpx_xslt_path = ROOT / "reports" / "polpx_xslt.json"
    workflow = json.loads(workflow_path.read_text(encoding="utf-8")) if workflow_path.exists() else None
    xslt = json.loads(xslt_path.read_text(encoding="utf-8")) if xslt_path.exists() else None
    polpx_xslt = json.loads(polpx_xslt_path.read_text(encoding="utf-8")) if polpx_xslt_path.exists() else None
    with (ROOT / "data" / "processed" / "quality_issues.csv").open(encoding="utf-8-sig", newline="") as stream:
        issues = list(csv.DictReader(stream))[:30]
    with (ROOT / "data" / "processed" / "file_manifest.csv").open(encoding="utf-8-sig", newline="") as stream:
        files = list(csv.DictReader(stream))
    with (ROOT / "data" / "processed" / "issue_cases.csv").open(encoding="utf-8-sig", newline="") as stream:
        jira_cases = list(csv.DictReader(stream))
    previews = []
    for title, relative_path in (
        ("HUPX curve points", "hupx/curve_points.csv"),
        ("POLPX indices", "polpx/indices.csv"),
        ("POLPX hourly", "polpx/hourly.csv"),
        ("ENTSO-E hourly", "entsoe/hourly.csv"),
        ("Derivatives", "derivatives/trading_stats.csv"),
    ):
        output_path = ROOT / "data" / "processed" / relative_path
        if not output_path.exists():
            continue
        with output_path.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream)
            columns = (reader.fieldnames or [])[:8]
            rows = [[record.get(column, "") for column in columns] for record in itertools.islice(reader, 5)]
        previews.append({"title": title, "columns": columns, "rows": rows})
    return render(request, "dashboard.html", {"summary": summary, "workflow": workflow, "xslt": xslt, "polpx_xslt": polpx_xslt, "issues": issues, "files": files, "jira_cases": jira_cases, "previews": previews})


def health(request):
    return HttpResponse("ok", content_type="text/plain")
