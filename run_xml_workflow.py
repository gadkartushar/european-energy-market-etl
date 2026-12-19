from __future__ import annotations

import argparse
import json
import os
import subprocess
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path


def lname(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def validate_gdmx(path: Path) -> dict[str, object]:
    root = ET.parse(path).getroot()
    # The supplied HUPX stylesheet emits this feed's GDMX vocabulary:
    # aggregatedCurve nodes containing agg points (not generic curve/point tags).
    counts = {
        "model": sum(1 for node in root.iter() if lname(node.tag).lower() == "model"),
        "profile": sum(1 for node in root.iter() if lname(node.tag).lower() == "profile"),
        "curve": sum(1 for node in root.iter() if lname(node.tag).lower() in {"aggregatedcurve", "curve"}),
        "point": sum(1 for node in root.iter() if lname(node.tag).lower() in {"agg", "point"}),
    }
    checks = {
        "xml_well_formed": True,
        "gdmx_root": lname(root.tag).lower() == "gdmxgd34",
        "has_model": counts["model"] > 0,
        "has_profile": counts["profile"] > 0,
        "has_curve_and_points": counts["curve"] > 0 and counts["point"] > 0,
    }
    return {"status": "PASS" if all(checks.values()) else "FAIL", "checks": checks, "counts": counts}


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the supplied HUPX XSLT 2.0 locally with Saxon and apply output quality checks.")
    parser.add_argument("--saxon-jar", type=Path, default=os.environ.get("SAXON_JAR"), help="Path to Saxon-HE jar (or set SAXON_JAR)")
    parser.add_argument("--xsd", type=Path, help="Optional applicable GDMX XSD; no company XSD was included in the provided files")
    args = parser.parse_args()
    root = Path(__file__).resolve().parent
    report: dict[str, object] = {
        "workflow": "HUPX XML -> supplied XSLT 2.0 -> GDMX XML -> structural and optional XSD validation",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "company_system": False,
        "results": [],
    }
    out_dir = root / "data/processed/xslt_gdmx"
    out_dir.mkdir(parents=True, exist_ok=True)
    inputs = sorted((root / "data/raw/hupx").glob("*.xml"))
    if not args.saxon_jar or not Path(args.saxon_jar).is_file():
        report["status"] = "BLOCKED_RUNTIME_MISSING"
        report["message"] = "Saxon-HE jar is required to execute these XSLT 2.0 stylesheets. Set SAXON_JAR or pass --saxon-jar."
        report["results"] = [{"input": p.name, "status": "NOT_RUN"} for p in inputs]
        (root / "reports").mkdir(exist_ok=True)
        (root / "reports/xml_workflow.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(json.dumps(report, indent=2))
        return 2

    xsl = root / "data/local_xslt/hupx/HUPX_AGG_CURVES_XSL_PORTFOLIO.xsl"
    for source in inputs:
        target = out_dir / f"{source.stem}.gdmx.xml"
        item: dict[str, object] = {"input": source.name, "output": str(target.relative_to(root))}
        try:
            run = subprocess.run(
                ["java", "-jar", str(Path(args.saxon_jar).resolve()), f"-s:{source}", f"-xsl:{xsl}", f"-o:{target}"],
                capture_output=True, text=True, timeout=180, check=False,
            )
            if run.returncode:
                raise RuntimeError((run.stderr or run.stdout).strip()[-3000:])
            item["xslt"] = "PASS"
            item["quality_gate"] = validate_gdmx(target)
            if args.xsd:
                try:
                    from lxml import etree
                    schema_doc = etree.parse(str(args.xsd))
                    schema = etree.XMLSchema(schema_doc)
                    schema.assertValid(etree.parse(str(target)))
                    item["xsd_validation"] = "PASS"
                except ImportError:
                    item["xsd_validation"] = "NOT_RUN: install lxml"
                except Exception as exc:
                    item["xsd_validation"] = f"FAIL: {exc}"
            else:
                item["xsd_validation"] = "NOT_CONFIGURED: no applicable XSD supplied"
            item["status"] = "PASS" if item["quality_gate"]["status"] == "PASS" and not str(item["xsd_validation"]).startswith("FAIL") else "FAIL"
        except Exception as exc:
            item.update({"status": "FAIL", "error": f"{type(exc).__name__}: {exc}"})
        report["results"].append(item)
    report["status"] = "COMPLETED" if all(x.get("status") == "PASS" for x in report["results"]) else "COMPLETED_WITH_ISSUES"
    (root / "reports").mkdir(exist_ok=True)
    (root / "reports/xml_workflow.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0 if report["status"] == "COMPLETED" else 1


if __name__ == "__main__":
    raise SystemExit(main())
