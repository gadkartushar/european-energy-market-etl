"""Optional Airflow DAG. Install this file into an Airflow dags folder."""
from datetime import datetime
from pathlib import Path
import sys

from airflow import DAG
from airflow.operators.python import PythonOperator

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))
from market_pipeline.pipeline import run_pipeline


def run_local_pipeline():
    summary = run_pipeline(PROJECT_ROOT)
    if summary["status"] != "COMPLETED":
        raise RuntimeError(f"Market data pipeline completed with issues: {summary}")
    return summary


with DAG(
    dag_id="energy_market_file_pipeline",
    description="Discover, validate, and load local market data files",
    start_date=datetime(2025, 1, 1),
    schedule=None,
    catchup=False,
    tags=["data-engineering", "market-data", "quality"],
) as dag:
    ingest_validate_publish = PythonOperator(
        task_id="ingest_validate_publish",
        python_callable=run_local_pipeline,
    )
