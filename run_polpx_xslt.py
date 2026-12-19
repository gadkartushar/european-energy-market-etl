from __future__ import annotations

import json
import os
import subprocess
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def main() -> int:
    saxon_jar = os.environ.get("SAXON_JAR", "")
    inputs = sorted((ROOT / "data/raw/polpx").glob("*.csv"))
    output_dir = ROOT / "data/processed/polpx/xslt_xml"
    output_dir.mkdir(parents=True, exist_ok=True)
    report: dict[str, object] = {
        "feed": "POLPX",
        "workflow": "POLPX CSV -> supplied XSLT 2.0 CSV-to-XML conversion -> XML structure check",
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "results": [],
    }
    if not saxon_jar or not Path(saxon_jar).is_file():
        report["status"] = "BLOCKED_RUNTIME_MISSING"
        report["message"] = "Set SAXON_JAR to the Saxon-HE jar from the full distribution, with its lib folder beside it."
        report["results"] = [{"input": p.name, "status": "NOT_RUN"} for p in inputs]
    elif not inputs:
        report["status"] = "NO_INPUT"
        report["results"] = []
    else:
        stylesheet = ROOT / "data/local_xslt/polpx/POLPX_EL_AUC_IND.xsl"
        results = []
        for source in inputs:
            target = output_dir / f"{source.stem}.xml"
            item: dict[str, object] = {"input": source.name, "output": str(target.relative_to(ROOT))}
            try:
                command = [
                    "java", "-jar", str(Path(saxon_jar).resolve()),
                    f"-xsl:{stylesheet}", "-it:main",
                    f"-o:{target}",
                    f"doc={source.resolve().as_uri()}",
                    "separator=;",
                ]
                run = subprocess.run(command, capture_output=True, text=True, timeout=180, check=False)
                if run.returncode:
                    raise RuntimeError((run.stderr or run.stdout).strip()[-3000:])
                xml_root = ET.parse(target).getroot()
                line_count = sum(1 for node in xml_root.iter() if local_name(node.tag) == "line")
                entry_count = sum(1 for node in xml_root.iter() if local_name(node.tag) == "entry")
                checks = {"xml_well_formed": True, "expected_file_root": local_name(xml_root.tag).lower() == "file", "has_rows": line_count > 0, "has_fields": entry_count > 0}
                item.update({"xslt": "PASS", "checks": checks, "line_count": line_count, "entry_count": entry_count,
                             "status": "PASS" if all(checks.values()) else "FAIL"})
            except Exception as exc:
                item.update({"status": "FAIL", "error": f"{type(exc).__name__}: {exc}"})
            results.append(item)
        report["results"] = results
        report["status"] = "COMPLETED" if all(x.get("status") == "PASS" for x in results) else "COMPLETED_WITH_ISSUES"
    report_dir = ROOT / "reports"
    report_dir.mkdir(exist_ok=True)
    (report_dir / "polpx_xslt.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0 if report["status"] in {"COMPLETED", "NO_INPUT"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
