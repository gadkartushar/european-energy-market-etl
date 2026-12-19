from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from market_pipeline.pipeline import run_pipeline  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Ingest and validate local energy-market files.")
    parser.add_argument("--root", type=Path, default=ROOT, help="Project folder")
    args = parser.parse_args()
    summary = run_pipeline(args.root.resolve())
    print(f"Pipeline status: {summary['status']}")
    print(f"Files processed: {summary['files_processed']} / {summary['files_discovered']}")
    print(f"Quality issues: {summary['quality_issue_count']}")
    print(f"SQLite database: {summary['database']}")
    print(f"Reports: {summary['reports_dir']}")
    return 0 if summary["status"] == "COMPLETED" else 1


if __name__ == "__main__":
    raise SystemExit(main())
