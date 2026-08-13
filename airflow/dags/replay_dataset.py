from __future__ import annotations

from datetime import datetime, timedelta

from airflow import DAG
from airflow.operators.trigger_dagrun import TriggerDagRunOperator

with DAG(
    dag_id="replay_dataset",
    start_date=datetime(2026, 1, 1),
    schedule=None,
    catchup=False,
    tags=["fusion", "replay"],
    default_args={"owner": "fusion", "retries": 0, "retry_delay": timedelta(seconds=10)},
    doc_md="Re-run fusion against whatever is already on `raw`. Upserts are idempotent.",
) as dag:
    TriggerDagRunOperator(
        task_id="trigger_fusion_pipeline",
        trigger_dag_id="fusion_pipeline",
        wait_for_completion=True,
        poke_interval=10,
        reset_dag_run=True,
        trigger_rule="all_success",
    )
