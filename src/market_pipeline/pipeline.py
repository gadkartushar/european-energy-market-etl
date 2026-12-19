from __future__ import annotations

import csv
import hashlib
import json
import re
import shutil
import sqlite3
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable


def local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def child_text(node: ET.Element, name: str, default: str = "") -> str:
    for child in node:
        if local_name(child.tag) == name:
            return (child.text or "").strip()
    return default


def number(value: str | None) -> float | None:
    if value is None:
        return None
    value = value.strip().replace(",", "")
    if not value or value in {"-", "—", "N/A", "n/a"}:
        return None
    try:
        return float(value.rstrip("%"))
    except ValueError:
        return None


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def make_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS ingest_files (
            file_name TEXT PRIMARY KEY, source_type TEXT NOT NULL, file_bytes INTEGER NOT NULL,
            sha256 TEXT NOT NULL, status TEXT NOT NULL, records_loaded INTEGER NOT NULL DEFAULT 0,
            detail TEXT NOT NULL DEFAULT '', processed_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS quality_issues (
            id INTEGER PRIMARY KEY, file_name TEXT NOT NULL, severity TEXT NOT NULL,
            rule_name TEXT NOT NULL, detail TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS hupx_curve_points (
            id INTEGER PRIMARY KEY, source_file TEXT NOT NULL, delivery_date TEXT NOT NULL,
            time_step_id TEXT NOT NULL, delivery_hour INTEGER, timezone TEXT NOT NULL,
            side TEXT NOT NULL, price_eur_mwh REAL, volume_mwh REAL
        );
        CREATE TABLE IF NOT EXISTS polpx_indices (
            id INTEGER PRIMARY KEY, source_file TEXT NOT NULL, snapshot_date TEXT,
            delivery_date TEXT, index_name TEXT NOT NULL, price_pln_mwh REAL,
            price_change_pct REAL, volume_mwh REAL, volume_change_pct REAL
        );
        CREATE TABLE IF NOT EXISTS polpx_hourly (
            id INTEGER PRIMARY KEY, source_file TEXT NOT NULL, delivery_date TEXT,
            interval_label TEXT NOT NULL, session TEXT NOT NULL,
            price_pln_mwh REAL, volume_mwh REAL
        );
        CREATE TABLE IF NOT EXISTS entsoe_hourly (
            id INTEGER PRIMARY KEY, source_file TEXT NOT NULL, source_row INTEGER NOT NULL,
            datetime TEXT NOT NULL, area TEXT NOT NULL, price REAL
        );
        CREATE TABLE IF NOT EXISTS derivative_stats (
            id INTEGER PRIMARY KEY, source_file TEXT NOT NULL, day_id TEXT,
            product_id TEXT, product_desc TEXT, contract_month TEXT,
            previous REAL, open_price REAL, high_price REAL, low_price REAL,
            last_trade REAL, avg_price REAL, set_price REAL, change_value REAL,
            volume REAL, nlt REAL, open_interest REAL, mtd_volume REAL
        );
        CREATE TABLE IF NOT EXISTS reference_outputs (
            id INTEGER PRIMARY KEY, source_file TEXT NOT NULL, reference_file TEXT NOT NULL,
            format TEXT NOT NULL, root_name TEXT NOT NULL, model_count INTEGER NOT NULL,
            profile_count INTEGER NOT NULL, curve_count INTEGER NOT NULL,
            point_count INTEGER NOT NULL, status TEXT NOT NULL, detail TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS issue_cases (
            issue_key TEXT PRIMARY KEY, source_system TEXT NOT NULL, summary TEXT NOT NULL,
            failure_status TEXT NOT NULL, initial_gate_decision TEXT NOT NULL,
            manual_run_count INTEGER NOT NULL, successful_manual_run_count INTEGER NOT NULL,
            recovery_status TEXT NOT NULL, root_cause TEXT NOT NULL, evidence_json TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_hupx_date ON hupx_curve_points(delivery_date, delivery_hour);
        CREATE INDEX IF NOT EXISTS idx_polpx_delivery ON polpx_indices(delivery_date, index_name);
        CREATE INDEX IF NOT EXISTS idx_entsoe_area_time ON entsoe_hourly(area, datetime);
        """
    )


def add_issue(conn: sqlite3.Connection, file_name: str, severity: str, rule: str, detail: str) -> None:
    conn.execute(
        "INSERT INTO quality_issues(file_name,severity,rule_name,detail) VALUES(?,?,?,?)",
        (file_name, severity, rule, detail),
    )


def date_from_hupx(value: str) -> str:
    for fmt in ("%d.%m.%Y", "%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(value, fmt).date().isoformat()
        except ValueError:
            continue
    raise ValueError(f"Unsupported HUPX delivery date: {value!r}")


def parse_hupx(path: Path, conn: sqlite3.Connection) -> int:
    tree = ET.parse(path)
    root = tree.getroot()
    delivery_day = next((n for n in root.iter() if local_name(n.tag) == "DeliveryDay"), None)
    if delivery_day is None:
        raise ValueError("Missing DeliveryDay element")
    date_node = next((n for n in delivery_day if local_name(n.tag) == "Day"), None)
    if date_node is None or not (date_node.text or "").strip():
        raise ValueError("Missing delivery date")
    delivery_date = date_from_hupx(date_node.text.strip())
    inserted = 0
    steps = 0
    for step in (n for n in delivery_day.iter() if local_name(n.tag) == "TimeStep"):
        step_id = child_text(step, "TimeStepID")
        hour: int | None = None
        if step_id.isdigit():
            hour = int(step_id) - 1
            if not 0 <= hour <= 23:
                add_issue(conn, path.name, "ERROR", "HUPX_HOUR_RANGE", f"Unexpected TimeStepID {step_id}")
                continue
        elif step_id.upper() == "3B":
            # Preserve the repeated daylight-saving hour as a distinct source step.
            hour = 2
        else:
            add_issue(conn, path.name, "ERROR", "HUPX_INVALID_HOUR", f"Unexpected TimeStepID {step_id!r}")
            continue
        steps += 1
        for side_name, side_label in (("Purchase", "BUY"), ("Sell", "SELL")):
            side_nodes = [n for n in step if local_name(n.tag) == side_name]
            for side in side_nodes:
                volume = number(child_text(side, "Volume"))
                price = number(child_text(side, "Price"))
                if volume is None or price is None:
                    add_issue(conn, path.name, "ERROR", "HUPX_POINT_VALUE", f"Missing or invalid {side_label} price/volume at step {step_id}")
                    continue
                conn.execute(
                    "INSERT INTO hupx_curve_points(source_file,delivery_date,time_step_id,delivery_hour,timezone,side,price_eur_mwh,volume_mwh) VALUES(?,?,?,?,?,?,?,?)",
                    (path.name, delivery_date, step_id, hour, "Europe/Budapest", side_label, price, volume),
                )
                inserted += 1
    if steps == 0:
        raise ValueError("No valid TimeStep elements found")
    if steps not in {23, 24, 25}:
        add_issue(conn, path.name, "WARN", "HUPX_STEP_COUNT", f"Found {steps} time steps; expected 23, 24, or 25 including DST days")
    return inserted


def parse_polpx(path: Path, conn: sqlite3.Connection) -> int:
    with path.open("r", encoding="utf-8-sig", errors="replace", newline="") as stream:
        rows = list(csv.reader(stream, delimiter=";"))
    if not rows:
        raise ValueError("Empty POLPX CSV")
    snapshot_raw = rows[0][0].strip() if rows[0] else ""
    snapshot_date = ""
    if re.fullmatch(r"\d{8}", snapshot_raw):
        snapshot_date = datetime.strptime(snapshot_raw, "%Y%m%d").date().isoformat()
    section = ""
    delivery_date: str | None = None
    inserted = 0
    for row in rows[1:]:
        if not row:
            continue
        label = row[0].strip()
        low = label.lower()
        joined = ";".join(row)
        if low == "indices":
            section = "indices"
            match = re.search(r"delivery on\s+(\d{2}-\d{2}-\d{4})", joined, re.I)
            delivery_date = datetime.strptime(match.group(1), "%d-%m-%Y").date().isoformat() if match else None
            continue
        if low == "hourly contracts":
            section = "hourly"
            match = re.search(r"delivery on\s+(\d{2}-\d{2}-\d{4})", joined, re.I)
            delivery_date = datetime.strptime(match.group(1), "%d-%m-%Y").date().isoformat() if match else delivery_date
            continue
        if low in {"index", "fixing i", "time"} or low.startswith("min.") or low.startswith("max."):
            continue
        if section == "indices" and len(row) >= 5:
            price = number(row[1])
            volume = number(row[3])
            if price is None and volume is None:
                continue
            conn.execute(
                "INSERT INTO polpx_indices(source_file,snapshot_date,delivery_date,index_name,price_pln_mwh,price_change_pct,volume_mwh,volume_change_pct) VALUES(?,?,?,?,?,?,?,?)",
                (path.name, snapshot_date or None, delivery_date, label, price, number(row[2]), volume, number(row[4])),
            )
            inserted += 1
        elif section == "hourly" and len(row) >= 7 and re.match(r"^\d{1,2}-", label):
            for offset, session in ((1, "FIXING_I"), (3, "FIXING_II"), (5, "CONTINUOUS")):
                if offset + 1 >= len(row):
                    continue
                price = number(row[offset])
                volume = number(row[offset + 1])
                conn.execute(
                    "INSERT INTO polpx_hourly(source_file,delivery_date,interval_label,session,price_pln_mwh,volume_mwh) VALUES(?,?,?,?,?,?)",
                    (path.name, delivery_date, label, session, price, volume),
                )
                inserted += 1
    if not any(r[0].strip().lower() == "indices" for r in rows if r):
        add_issue(conn, path.name, "ERROR", "POLPX_SECTION_MISSING", "No Indices section found")
    if not any(r[0].strip().lower() == "hourly contracts" for r in rows if r):
        add_issue(conn, path.name, "WARN", "POLPX_HOURLY_SECTION_MISSING", "No Hourly contracts section found")
    if inserted == 0:
        raise ValueError("No index or hourly observations parsed")
    return inserted


def parse_entsoe(path: Path, conn: sqlite3.Connection) -> int:
    inserted = 0
    source_row = 1
    null_price = 0
    seen_columns: list[str] = []
    root = path.parents[3]
    wide_dir = root / "data" / "processed" / "entsoe"
    wide_dir.mkdir(parents=True, exist_ok=True)
    wide_export = wide_dir / f"{path.stem}_wide.csv"
    wide_export.parent.mkdir(parents=True, exist_ok=True)
    with path.open("r", encoding="utf-8-sig", errors="replace", newline="") as stream, wide_export.open("w", encoding="utf-8-sig", newline="") as out_stream:
        reader = csv.DictReader(stream)
        if not reader.fieldnames or not {"datetime", "country", "price"}.issubset(reader.fieldnames):
            raise ValueError("ENTSO-E file must contain datetime, country, and price columns")
        seen_columns = list(reader.fieldnames)
        wide_writer = csv.DictWriter(out_stream, fieldnames=seen_columns, extrasaction="ignore")
        wide_writer.writeheader()
        batch: list[tuple[str, int, str, str, float | None]] = []
        for row in reader:
            source_row += 1
            # Preserve every provided ENTSO-E field in its source-wide silver export.
            wide_writer.writerow(row)
            timestamp = (row.get("datetime") or "").strip()
            area = (row.get("country") or "").strip()
            if not timestamp or not area:
                add_issue(conn, path.name, "ERROR", "ENTSOE_KEY_MISSING", f"Missing timestamp or area at input row {source_row}")
                continue
            price = number(row.get("price"))
            null_price += price is None
            batch.append((path.name, source_row, timestamp, area, price))
            if len(batch) >= 2500:
                conn.executemany("INSERT INTO entsoe_hourly(source_file,source_row,datetime,area,price) VALUES(?,?,?,?,?)", batch)
                inserted += len(batch)
                batch.clear()
        if batch:
            conn.executemany("INSERT INTO entsoe_hourly(source_file,source_row,datetime,area,price) VALUES(?,?,?,?,?)", batch)
            inserted += len(batch)
    if len(seen_columns) != 39:
        add_issue(conn, path.name, "WARN", "ENTSOE_COLUMN_COUNT", f"Found {len(seen_columns)} columns; supplied sample has 39")
    if null_price:
        add_issue(conn, path.name, "WARN", "ENTSOE_PRICE_NULL", f"{null_price} rows have a blank or non-numeric price")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_entsoe_key ON entsoe_hourly(datetime,area)")
    return inserted


def parse_derivatives(path: Path, conn: sqlite3.Connection) -> int:
    inserted = 0
    with path.open("r", encoding="latin-1", errors="replace", newline="") as stream:
        reader = csv.DictReader(stream, delimiter="|")
        required = {"day_id", "prod_id", "contract_month", "volume"}
        if not reader.fieldnames or not required.issubset(reader.fieldnames):
            raise ValueError(f"Derivative CSV missing required columns: {sorted(required)}")
        fields = ("day_id", "prod_id", "prod_desc", "contract_month", "previous", "open_price", "high_price", "low_price", "last_trade", "avg_price", "set_price", "change", "volume", "nlt", "open_interest", "mtd_volume")
        for row in reader:
            values: list[Any] = [path.name]
            for field in fields:
                raw = (row.get(field) or "").strip()
                values.append(raw if field in {"day_id", "prod_id", "prod_desc", "contract_month"} else number(raw))
            conn.execute(
                "INSERT INTO derivative_stats(source_file,day_id,product_id,product_desc,contract_month,previous,open_price,high_price,low_price,last_trade,avg_price,set_price,change_value,volume,nlt,open_interest,mtd_volume) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                values,
            )
            inserted += 1
    return inserted


def inspect_xml_reference(path: Path, source_file: str, file_format: str, conn: sqlite3.Connection) -> dict[str, Any]:
    tree = ET.parse(path)
    root = tree.getroot()
    name = local_name(root.tag)
    models = [n for n in root.iter() if local_name(n.tag).lower() == "model"]
    profiles = [n for n in root.iter() if local_name(n.tag).lower() == "profile"]
    curves = [n for n in root.iter() if local_name(n.tag).lower() == "aggregatedcurve"]
    points = [n for n in root.iter() if local_name(n.tag).lower() == "agg"]
    status = "PASS"
    details: list[str] = []
    if not (name.lower().endswith("gd34") or name.lower() == "gd34"):
        status = "FAIL"
        details.append(f"Unexpected root element: {name}")
    if not models:
        status = "FAIL"
        details.append("No model elements found")
    if file_format == "HUPX_GDMX" and (not profiles or not curves or not points):
        status = "FAIL"
        details.append("HUPX GDMX output is missing profile, curve, or aggregated points")
    conn.execute(
        "INSERT INTO reference_outputs(source_file,reference_file,format,root_name,model_count,profile_count,curve_count,point_count,status,detail) VALUES(?,?,?,?,?,?,?,?,?,?)",
        (source_file, path.name, file_format, name, len(models), len(profiles), len(curves), len(points), status, "; ".join(details)),
    )
    if status != "PASS":
        add_issue(conn, path.name, "ERROR", "GDMX_REFERENCE_INVALID", "; ".join(details))
    return {"models": len(models), "profiles": len(profiles), "curves": len(curves), "points": len(points), "status": status}


def inspect_derivative_xml(path: Path, source_path: Path, conn: sqlite3.Connection) -> dict[str, Any]:
    root = ET.parse(path).getroot()
    lines = [n for n in root.iter() if local_name(n.tag) == "line"]
    values = [[(e.text or "").strip() for e in line if local_name(e.tag) == "entry"] for line in lines]
    csv_rows = 0
    with source_path.open("r", encoding="latin-1", errors="replace", newline="") as stream:
        csv_rows = sum(1 for _ in csv.DictReader(stream, delimiter="|")) + 1
    header_match = bool(values and values[0] and values[0][0] == "day_id")
    status = "PASS" if len(values) == csv_rows and header_match else "WARN"
    detail = f"CSV lines including header={csv_rows}; XML lines={len(values)}; header match={header_match}"
    conn.execute(
        "INSERT INTO reference_outputs(source_file,reference_file,format,root_name,model_count,profile_count,curve_count,point_count,status,detail) VALUES(?,?,?,?,?,?,?,?,?,?)",
        (source_path.name, path.name, "CSV_XML_REFERENCE", local_name(root.tag), 0, 0, 0, max(0, len(values) - 1), status, detail),
    )
    if status == "WARN":
        add_issue(conn, path.name, "WARN", "CSV_XML_RECONCILIATION", detail)
    return {"csv_lines": csv_rows, "xml_lines": len(values), "header_match": header_match, "status": status}


def process_files(root: Path, conn: sqlite3.Connection) -> tuple[int, int, dict[str, int]]:
    specs: list[tuple[str, Path, Any]] = [
        ("HUPX_XML", root / "data/raw/hupx", parse_hupx),
        ("POLPX_CSV", root / "data/raw/polpx", parse_polpx),
        ("ENTSOE_CSV", root / "data/raw/entsoe", parse_entsoe),
        ("DERIVATIVE_CSV", root / "data/raw/derivatives", parse_derivatives),
    ]
    discovered = 0
    processed = 0
    source_rows: dict[str, int] = Counter()
    conn.execute("BEGIN")
    try:
        for source_type, folder, parser in specs:
            files = sorted(folder.glob("*.xml" if source_type == "HUPX_XML" else "*.csv"))
            for path in files:
                discovered += 1
                file_hash = sha256(path)
                status, detail, count = "COMPLETED", "", 0
                try:
                    count = parser(path, conn)
                    processed += 1
                    source_rows[source_type] += count
                except Exception as exc:  # retain other feed results and make the failed file visible
                    status, detail = "FAILED", f"{type(exc).__name__}: {exc}"
                    add_issue(conn, path.name, "ERROR", "FILE_PROCESSING", detail)
                conn.execute(
                    "INSERT OR REPLACE INTO ingest_files(file_name,source_type,file_bytes,sha256,status,records_loaded,detail,processed_at) VALUES(?,?,?,?,?,?,?,?)",
                    (path.name, source_type, path.stat().st_size, file_hash, status, count, detail, datetime.now().astimezone().isoformat(timespec="seconds")),
                )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return discovered, processed, dict(source_rows)


def process_references(root: Path, conn: sqlite3.Connection) -> int:
    count = 0
    hupx_ref = root / "data/reference/hupx_gdmx"
    for source in sorted((root / "data/raw/hupx").glob("*.xml")):
        ref = hupx_ref / source.name
        if not ref.exists():
            add_issue(conn, source.name, "WARN", "HUPX_GDMX_REFERENCE_MISSING", "No matching GDMX reference output")
            continue
        try:
            inspect_xml_reference(ref, source.name, "HUPX_GDMX", conn)
            count += 1
        except Exception as exc:
            add_issue(conn, ref.name, "ERROR", "GDMX_REFERENCE_PARSE", str(exc))
    polpx_ref = root / "data/reference/polpx_gdmx"
    for source in sorted((root / "data/raw/polpx").glob("*.csv")):
        ref = polpx_ref / f"{source.name}.xml"
        if not ref.exists():
            add_issue(conn, source.name, "WARN", "POLPX_GDMX_REFERENCE_MISSING", "No matching GDMX reference output")
            continue
        try:
            inspect_xml_reference(ref, source.name, "POLPX_GDMX", conn)
            count += 1
        except Exception as exc:
            add_issue(conn, ref.name, "ERROR", "GDMX_REFERENCE_PARSE", str(exc))
    derivative_folder = root / "data/reference/derivatives_gdmx"
    for source in sorted((root / "data/raw/derivatives").glob("*.csv")):
        ref = derivative_folder / f"{source.name}.xml"
        if not ref.exists():
            add_issue(conn, source.name, "WARN", "DERIVATIVE_XML_REFERENCE_MISSING", "No matching XML output")
            continue
        try:
            inspect_derivative_xml(ref, source, conn)
            count += 1
        except Exception as exc:
            add_issue(conn, ref.name, "ERROR", "DERIVATIVE_XML_PARSE", str(exc))
    conn.commit()
    return count


def process_issue_cases(root: Path, conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """Load normalized Jira case files and verify the documented recovery evidence."""
    cases: list[dict[str, Any]] = []
    issues_dir = root / "data/issues"
    for path in sorted(issues_dir.glob("*.json")):
        if path.name.lower() == "issue_template.json":
            continue
        item = json.loads(path.read_text(encoding="utf-8-sig"))
        failure = item.get("failure", {})
        recovery = item.get("manual_recovery", {})
        runs = recovery.get("runs", [])
        success_runs = [
            run for run in runs
            if run.get("status") == "SUCCESS" and int(run.get("models", 0)) > 0 and int(run.get("profiles", 0)) > 0
        ]
        initial_gate = "BLOCK_PUBLISH" if failure.get("result") == "FAILED_EMPTY_GDMX" else "REVIEW_REQUIRED"
        recovery_status = "MANUAL_RERUNS_VERIFIED" if runs and len(success_runs) == len(runs) else "RECOVERY_NOT_FULLY_VERIFIED"
        case = {
            "issue_key": item["issue_key"],
            "source_system": item.get("source_system", "unspecified"),
            "summary": item.get("summary", ""),
            "failure_status": failure.get("result", "UNKNOWN"),
            "initial_gate_decision": initial_gate,
            "manual_run_count": len(runs),
            "successful_manual_run_count": len(success_runs),
            "recovery_status": recovery_status,
            "root_cause": item.get("root_cause", "Not provided"),
            "evidence_json": json.dumps(recovery, ensure_ascii=False, separators=(",", ":")),
        }
        conn.execute(
            "INSERT OR REPLACE INTO issue_cases(issue_key,source_system,summary,failure_status,initial_gate_decision,manual_run_count,successful_manual_run_count,recovery_status,root_cause,evidence_json) VALUES(?,?,?,?,?,?,?,?,?,?)",
            tuple(case.values()),
        )
        cases.append(case)
    conn.commit()
    return cases


def export_table(conn: sqlite3.Connection, table: str, path: Path) -> int:
    cursor = conn.execute(f'SELECT * FROM "{table}"')
    rows = cursor.fetchall()
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow([column[0] for column in cursor.description])
        writer.writerows(rows)
    return len(rows)


def write_reports(root: Path, conn: sqlite3.Connection, discovered: int, processed: int, source_rows: dict[str, int], references: int, issue_cases: list[dict[str, Any]]) -> dict[str, Any]:
    reports = root / "reports"
    processed_dir = root / "data/processed"
    reports.mkdir(parents=True, exist_ok=True)
    processed_dir.mkdir(parents=True, exist_ok=True)
    for table, folder, name in (
        ("hupx_curve_points", "hupx", "curve_points.csv"),
        ("polpx_indices", "polpx", "indices.csv"),
        ("polpx_hourly", "polpx", "hourly.csv"),
        ("entsoe_hourly", "entsoe", "hourly.csv"),
        ("derivative_stats", "derivatives", "trading_stats.csv"),
        ("reference_outputs", "", "reference_validation.csv"),
        ("issue_cases", "", "issue_cases.csv"),
        ("ingest_files", "", "file_manifest.csv"),
        ("quality_issues", "", "quality_issues.csv"),
    ):
        export_folder = processed_dir / folder if folder else processed_dir
        export_folder.mkdir(parents=True, exist_ok=True)
        export_table(conn, table, export_folder / name)
    source_counts = {
        table: conn.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
        for table in ("hupx_curve_points", "polpx_indices", "polpx_hourly", "entsoe_hourly", "derivative_stats")
    }
    wide_exports: list[dict[str, Any]] = []
    for path in sorted(processed_dir.rglob("*_wide.csv")):
        with path.open("r", encoding="utf-8-sig", newline="") as stream:
            reader = csv.reader(stream)
            columns = len(next(reader, []))
        source_name = path.name.removesuffix("_wide.csv") + ".csv"
        manifest_row = conn.execute("SELECT records_loaded FROM ingest_files WHERE file_name=?", (source_name,)).fetchone()
        wide_exports.append({"file": path.name, "rows": manifest_row[0] if manifest_row else None, "columns": columns})
    severity = dict(conn.execute("SELECT severity,COUNT(*) FROM quality_issues GROUP BY severity").fetchall())
    incident_result: dict[str, Any] = {"status": "NOT_CONFIGURED"}
    if issue_cases:
        case = issue_cases[0]
        incident = json.loads((root / "data/issues" / f"{case['issue_key']}.json").read_text(encoding="utf-8-sig"))
        fixture_xml = root / "data/fixtures/hupx_empty_model_output.xml"
        fixture_tree = ET.parse(fixture_xml)
        fixture_root = fixture_tree.getroot()
        fixture_models = sum(1 for node in fixture_root.iter() if local_name(node.tag).lower() == "model")
        fixture_profiles = sum(1 for node in fixture_root.iter() if local_name(node.tag).lower() == "profile")
        gate_decision = "BLOCK_PUBLISH" if fixture_models == 0 or fixture_profiles == 0 else "ALLOW_PUBLISH"
        incident_result = {
            "issue_key": case["issue_key"],
            "failing_input_not_present_in_supplied_archive": incident.get("failure", {}).get("input_file"),
            "observed_failure": incident.get("failure", {}).get("message"),
            "root_cause": incident.get("root_cause"),
            "synthetic_fixture_model_count": fixture_models,
            "synthetic_fixture_profile_count": fixture_profiles,
            "local_quality_gate_decision": gate_decision,
            "manual_run_count": case["manual_run_count"],
            "successful_manual_run_count": case["successful_manual_run_count"],
            "recovery_evidence_status": case["recovery_status"],
            "note": "Manual follow-up runs are evidenced; the original failing input and exact corrective action are not in the archive.",
        }
        (reports / "incident_gate_replay.json").write_text(json.dumps(incident_result, indent=2), encoding="utf-8")
    failed_files = conn.execute("SELECT COUNT(*) FROM ingest_files WHERE status='FAILED'").fetchone()[0]
    references_failed = conn.execute("SELECT COUNT(*) FROM reference_outputs WHERE status='FAIL'").fetchone()[0]
    error_issues = conn.execute("SELECT COUNT(*) FROM quality_issues WHERE severity='ERROR'").fetchone()[0]
    issue_count = conn.execute("SELECT COUNT(*) FROM quality_issues").fetchone()[0]
    status = "COMPLETED" if failed_files == 0 and references_failed == 0 and error_issues == 0 else "COMPLETED_WITH_ERRORS"
    summary = {
        "project": "Enterprise Market Data Transformation and Quality Pipeline",
        "status": status,
        "files_discovered": discovered,
        "files_processed": processed,
        "reference_outputs_checked": references,
        "issue_cases_loaded": len(issue_cases),
        "source_record_counts": source_counts,
        "wide_source_exports": wide_exports,
        "source_parser_counts": source_rows,
        "quality_issue_count": issue_count,
        "error_issue_count": error_issues,
        "issues_by_severity": severity,
        "failed_input_files": failed_files,
        "invalid_reference_outputs": references_failed,
        "incident_gate_demo": incident_result,
        "database": str((processed_dir / "market_data.sqlite3").resolve()),
        "reports_dir": str(reports.resolve()),
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
    }
    (reports / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def run_pipeline(root: Path) -> dict[str, Any]:
    root = root.resolve()
    processed_dir = root / "data/processed"
    processed_dir.mkdir(parents=True, exist_ok=True)
    for stale_wide_export in processed_dir.glob("silver_*_wide.csv"):
        stale_wide_export.unlink()
    database = processed_dir / "market_data.sqlite3"
    if database.exists():
        database.unlink()
    conn = sqlite3.connect(database)
    conn.execute("PRAGMA synchronous=NORMAL")
    try:
        make_schema(conn)
        discovered, processed, source_rows = process_files(root, conn)
        references = process_references(root, conn)
        issue_cases = process_issue_cases(root, conn)
        return write_reports(root, conn, discovered, processed, source_rows, references, issue_cases)
    finally:
        conn.close()
