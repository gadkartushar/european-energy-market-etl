"""Create a structure-only profile for a new CSV, XML, JSON, or text input."""
from __future__ import annotations

import argparse
import csv
import json
import re
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent


def text_encoding(path: Path) -> str:
    for encoding in ("utf-8-sig", "utf-16", "cp1252", "latin-1"):
        try:
            with path.open("r", encoding=encoding, newline="") as stream:
                stream.read(65536)
            return encoding
        except UnicodeError:
            continue
    return "utf-8"


def value_type(value: str) -> str:
    value = value.strip()
    if not value:
        return "blank"
    if value.lower() in {"true", "false", "yes", "no"}:
        return "boolean"
    try:
        int(value)
        return "integer"
    except ValueError:
        pass
    try:
        float(value.replace(",", "").rstrip("%"))
        return "decimal_or_percentage"
    except ValueError:
        pass
    try:
        datetime.fromisoformat(value.replace("Z", "+00:00"))
        return "date_or_datetime"
    except ValueError:
        pass
    if re.fullmatch(r"\d{8}", value):
        return "date_candidate_YYYYMMDD"
    return "text"


def profile_csv(path: Path) -> dict[str, Any]:
    encoding = text_encoding(path)
    with path.open("r", encoding=encoding, newline="") as stream:
        sample = stream.read(12000)
        sample_lines = [line for line in sample.splitlines()[:100] if line.strip()]
        scores: dict[str, tuple[float, float]] = {}
        for candidate in (",", ";", "|", "\t"):
            field_counts = [len(row) for row in csv.reader(sample_lines, delimiter=candidate) if row]
            if field_counts:
                scores[candidate] = (sum(field_counts) / len(field_counts), sum(count > 1 for count in field_counts) / len(field_counts))
        delimiter = max(scores, key=scores.get) if scores else ","
        if scores and max(scores.values())[0] <= 1:
            try:
                delimiter = csv.Sniffer().sniff(sample, delimiters=",;|\t").delimiter
            except csv.Error:
                pass
    widths: Counter[int] = Counter()
    header_candidates: list[tuple[int, list[str], int, float]] = []
    row_count = 0
    keywords = ("time", "date", "price", "volume", "index", "change", "area", "country", "delivery", "hour", "mwh", "mw", "id", "timestamp", "product")
    with path.open("r", encoding=encoding, newline="") as stream:
        for line_number, row in enumerate(csv.reader(stream, delimiter=delimiter), start=1):
            if not row or all(not cell.strip() for cell in row):
                continue
            row_count += 1
            widths[len(row)] += 1
            normalized = [cell.strip().lower() for cell in row]
            keyword_score = sum(any(token in cell for token in keywords) for cell in normalized)
            text_ratio = sum(value_type(cell) == "text" for cell in row) / max(len(row), 1)
            if len(row) > 1 and keyword_score > 0 and len(header_candidates) < 300:
                header_candidates.append((line_number, row, keyword_score, text_ratio))
    if not widths:
        raise ValueError("CSV contains no rows")
    primary_width = max(widths)
    candidates = [item for item in header_candidates if len(item[1]) == primary_width]
    if candidates:
        selected = max(candidates, key=lambda item: (item[2], item[3], -item[0]))
        header_line, headers = selected[0], [cell.strip() for cell in selected[1]]
    else:
        with path.open("r", encoding=encoding, newline="") as stream:
            header_line, headers = next(
                (line_no, row) for line_no, row in enumerate(csv.reader(stream, delimiter=delimiter), start=1)
                if row and len(row) == primary_width
            )
    blank_counts = [0] * primary_width
    types: list[Counter[str]] = [Counter() for _ in headers]
    sampled: list[int] = [0] * primary_width
    primary_rows = 0
    with path.open("r", encoding=encoding, newline="") as stream:
        for line_number, row in enumerate(csv.reader(stream, delimiter=delimiter), start=1):
            if line_number == header_line or len(row) != primary_width or not row:
                continue
            primary_rows += 1
            for index, value in enumerate(row):
                value = value.strip()
                if not value:
                    blank_counts[index] += 1
                elif sampled[index] < 2000:
                    types[index][value_type(value)] += 1
                    sampled[index] += 1
    columns = []
    for index, name in enumerate(headers):
        kinds = types[index]
        columns.append({
            "name": name,
            "inferred_type_sample": kinds.most_common(1)[0][0] if kinds else "all_blank",
            "sampled_nonblank_values": sampled[index],
            "blank_rows": blank_counts[index],
            "blank_percent": round((blank_counts[index] / row_count * 100) if row_count else 0, 3),
        })
    return {
        "format": "CSV",
        "encoding": encoding,
        "delimiter": "TAB" if delimiter == "\t" else delimiter,
        "header_count": len(headers),
        "row_count": row_count,
        "primary_header_line": header_line,
        "primary_layout_rows": primary_rows,
        "rows_with_other_field_counts": row_count - primary_rows - 1,
        "row_width_distribution": {str(width): count for width, count in sorted(widths.items())},
        "secondary_header_candidates": [
            {"line": line_number, "fields": [cell.strip() for cell in row]}
            for line_number, row, _, text_ratio in header_candidates
            if line_number != header_line and text_ratio >= 0.7
        ][:12],
        "duplicate_header_names": sorted(name for name, count in Counter(headers).items() if count > 1),
        "columns": columns,
        "data_values_written_to_profile": False,
    }


def profile_xml(path: Path) -> dict[str, Any]:
    counts: Counter[str] = Counter()
    root_name = ""
    for event, node in ET.iterparse(path, events=("start", "end")):
        name = node.tag.rsplit("}", 1)[-1]
        if event == "start" and not root_name:
            root_name = name
        if event == "end":
            counts[name] += 1
            node.clear()
    return {
        "format": "XML",
        "root_element": root_name,
        "element_counts": dict(counts.most_common()),
        "data_values_written_to_profile": False,
    }


def profile_json(path: Path) -> dict[str, Any]:
    text = path.read_text(encoding=text_encoding(path))
    try:
        data = json.loads(text)
        if isinstance(data, dict):
            return {"format": "JSON", "top_level_type": "object", "keys": sorted(data.keys()), "data_values_written_to_profile": False}
        if isinstance(data, list):
            first = data[0] if data else None
            return {"format": "JSON", "top_level_type": "array", "item_count": len(data), "first_item_keys": sorted(first.keys()) if isinstance(first, dict) else [], "data_values_written_to_profile": False}
        return {"format": "JSON", "top_level_type": type(data).__name__, "data_values_written_to_profile": False}
    except json.JSONDecodeError:
        count = 0
        first_keys: list[str] = []
        for line in text.splitlines():
            if not line.strip():
                continue
            item = json.loads(line)
            count += 1
            if not first_keys and isinstance(item, dict):
                first_keys = sorted(item.keys())
        return {"format": "JSON Lines", "record_count": count, "first_record_keys": first_keys, "data_values_written_to_profile": False}


def main() -> int:
    parser = argparse.ArgumentParser(description="Profile a new input file before adding a source parser.")
    parser.add_argument("--path", required=True, type=Path, help="CSV, XML, JSON, or text input file")
    parser.add_argument("--issue-key", default="ad-hoc", help="Jira key or short case folder name")
    args = parser.parse_args()
    path = args.path.expanduser().resolve()
    if not path.is_file():
        parser.error(f"Input file does not exist: {path}")
    suffix = path.suffix.lower()
    if suffix in {".csv", ".tsv"}:
        details = profile_csv(path)
    elif suffix == ".xml":
        details = profile_xml(path)
    elif suffix in {".json", ".jsonl", ".ndjson"}:
        details = profile_json(path)
    else:
        with path.open("rb") as stream:
            line_count = sum(1 for _ in stream)
        details = {"format": "TEXT_OR_BINARY", "line_count": line_count, "data_values_written_to_profile": False}
    safe_key = re.sub(r"[^A-Za-z0-9_.-]+", "_", args.issue_key)
    safe_name = re.sub(r"[^A-Za-z0-9_.-]+", "_", path.stem)
    output_dir = ROOT / "reports" / "profiles"
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / f"{safe_key}_{safe_name}.json"
    report = {
        "issue_key": args.issue_key,
        "input_file": path.name,
        "input_bytes": path.stat().st_size,
        "profiled_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        **details,
        "next_step": "Compare this profile with the Jira error and expected output, then add a source-specific parser and validation rule.",
    }
    output_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Profile created: {output_path}")
    print(f"Detected format: {details['format']}")
    if details["format"] == "CSV":
        print(f"Rows: {details['row_count']}; primary header columns: {details['header_count']}; delimiter: {details['delimiter']!r}")
        print(f"Primary header line: {details['primary_header_line']}; rows with other field counts: {details['rows_with_other_field_counts']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
