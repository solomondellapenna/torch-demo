from __future__ import annotations

import json
import os
from datetime import datetime, timedelta

from airflow import DAG
from airflow.operators.python import PythonOperator, ShortCircuitOperator

from fusion.models import RawRecord
from fusion.pipeline import run
from fusion.store import connect, insert_ingest_audit, upsert_events

KAFKA_BROKERS = os.environ.get("KAFKA_BROKERS", "kafka:9092")
FUSION_DSN = os.environ.get("FUSION_DSN", "postgresql://fusion:fusion@postgres:5432/fusion")
RAW_TOPIC = "raw"
DLQ_TOPIC = "dead-letter"
AUDIT_TOPIC = "audit.ingest"
GROUP_ID = os.environ.get("FUSION_KAFKA_GROUP", "airflow-fusion")


def _consumer(topic: str, group_id: str, timeout_ms: int = 8000):
    from kafka import KafkaConsumer

    return KafkaConsumer(
        topic,
        bootstrap_servers=KAFKA_BROKERS.split(","),
        group_id=group_id,
        enable_auto_commit=False,
        auto_offset_reset="earliest",
        consumer_timeout_ms=timeout_ms,
        value_deserializer=lambda b: b,
    )


def _producer():
    from kafka import KafkaProducer

    return KafkaProducer(
        bootstrap_servers=KAFKA_BROKERS.split(","),
        value_serializer=lambda v: json.dumps(v).encode("utf-8"),
        acks="all",
    )


def extract(**_ctx) -> list[dict]:
    """Read a bounded batch from Kafka `raw`. Offsets are not the workflow."""
    consumer = _consumer(RAW_TOPIC, f"{GROUP_ID}-extract")
    batch: list[str] = []
    try:
        for msg in consumer:
            batch.append(msg.value.decode("utf-8"))
            if len(batch) >= 500:
                break
    finally:
        consumer.close()
    return batch


def has_messages(**ctx) -> bool:
    batch = ctx["ti"].xcom_pull(task_ids="extract") or []
    return len(batch) > 0


def normalize_validate_fuse_assign_load(**ctx) -> int:
    """Library stages: normalize → validate → fuse → assign_status → upsert.

    Airflow does not wait on a human. Promotion of pending_review is the API.
    """
    batch = ctx["ti"].xcom_pull(task_ids="extract") or []
    records: list[RawRecord] = []
    producer = _producer()
    for raw in batch:
        try:
            body = json.loads(raw)
            records.append(RawRecord(
                source_name=body["source_name"],
                source_record_id=str(body["source_record_id"]),
                content_type=body.get("content_type", "application/json"),
                collected_at=body.get("collected_at", ""),
                payload=body.get("payload") or {},
            ))
        except (json.JSONDecodeError, KeyError, TypeError) as exc:
            producer.send(DLQ_TOPIC, {"error": str(exc), "raw": raw[:2000]})
    producer.flush()

    events = run(records)
    conn = connect(FUSION_DSN)
    try:
        upsert_events(conn, events, actor="airflow")
    finally:
        conn.close()
    return len(events)


def ship_ingest_audit(**_ctx) -> int:
    consumer = _consumer(AUDIT_TOPIC, "airflow-ingest-audit", timeout_ms=5000)
    conn = connect(FUSION_DSN)
    count = 0
    try:
        for msg in consumer:
            try:
                row = json.loads(msg.value.decode("utf-8"))
            except json.JSONDecodeError:
                continue
            insert_ingest_audit(conn, row)
            count += 1
        consumer.commit()
    finally:
        consumer.close()
        conn.close()
    return count


default_args = {
    "owner": "fusion",
    "retries": 2,
    "retry_delay": timedelta(seconds=20),
}

with DAG(
    dag_id="fusion_pipeline",
    default_args=default_args,
    start_date=datetime(2026, 1, 1),
    schedule="*/1 * * * *",
    catchup=False,
    max_active_runs=1,
    tags=["fusion"],
    doc_md="Ingest is Vector. This DAG is the only processing path.",
) as dag:
    extract_task = PythonOperator(task_id="extract", python_callable=extract)
    gate = ShortCircuitOperator(task_id="has_messages", python_callable=has_messages)
    process = PythonOperator(
        task_id="normalize_validate_fuse_assign_load",
        python_callable=normalize_validate_fuse_assign_load,
    )
    audit = PythonOperator(task_id="ship_ingest_audit", python_callable=ship_ingest_audit)

    extract_task >> gate >> process >> audit
