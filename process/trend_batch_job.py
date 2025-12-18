from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List

import psycopg2
from psycopg2.extras import execute_values
from pyspark.sql import SparkSession
from pyspark.sql.functions import (
    col,
    collect_list,
    current_timestamp,
    lit,
    map_from_entries,
    struct,
    sum as spark_sum,
    when,
)

# Paths relative to the repo root
PROJECT_ROOT = Path(__file__).resolve().parents[1]
RAW_LATEST = PROJECT_ROOT / "data" / "raw" / "latest"
RAW_PREVIOUS = PROJECT_ROOT / "data" / "raw" / "previous"
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
POSTGRES_URL = os.getenv("POSTGRES_URL") or os.getenv("DATABASE_URL")
if not POSTGRES_URL:
    raise RuntimeError("POSTGRES_URL (or DATABASE_URL) must be set; SQLite fallback removed.")


def get_spark() -> SparkSession:
    """Create a Spark session configured for the batch job."""
    return (
        SparkSession.builder.appName("TrendBatchJob")
        .config("spark.sql.session.timeZone", "UTC")
        # Bind explicitly to localhost to avoid Py4J gateway bind issues on macOS.
        .config("spark.driver.bindAddress", "127.0.0.1")
        .config("spark.driver.host", "127.0.0.1")
        .getOrCreate()
    )


def _read_snapshot(spark: SparkSession, directory: Path):
    if not any(directory.glob("*.json")):
        raise FileNotFoundError(f"No JSON snapshots found in {directory}")
    return spark.read.json(str(directory))


def _calculate_metrics(spark: SparkSession):
    current = _read_snapshot(spark, RAW_LATEST)
    previous = _read_snapshot(spark, RAW_PREVIOUS)

    # Aggregate per term and per source to keep a breakdown that surfaces in the API.
    current_by_source = (
        current.groupBy("term", "source")
        .agg(spark_sum("volume").alias("volume_by_source"))
        .cache()
    )

    current_rollup = (
        current_by_source.groupBy("term")
        .agg(
            spark_sum("volume_by_source").alias("current_volume"),
            map_from_entries(
                collect_list(struct(col("source"), col("volume_by_source")))
            ).alias("source_breakdown"),
        )
        .cache()
    )

    # Previous snapshot for momentum comparison.
    previous_rollup = previous.groupBy("term").agg(
        spark_sum("volume").alias("previous_volume")
    )

    joined = current_rollup.join(previous_rollup, ["term"], "left").fillna(
        {"previous_volume": 0}
    )

    with_metrics = (
        joined.withColumn(
            "momentum_pct",
            when(
                col("previous_volume") > 0,
                ((col("current_volume") - col("previous_volume")) / col("previous_volume"))
                * 100,
            ).otherwise(lit(None)),
        )
        .withColumn(
            "state",
            when(col("momentum_pct") >= 20, lit("TRENDING"))
            .when(col("momentum_pct") <= -5, lit("DECLINING"))
            .otherwise(lit("STABLE")),
        )
        .withColumn("updated_at", current_timestamp())
    )

    return with_metrics.orderBy(col("momentum_pct").desc_nulls_last())


def _export_json(records: List[Dict], destination: Path):
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(records, indent=2))


def _persist_postgres(records: List[Dict], url: str):
    """Persist trends into Postgres using the same schema the API reads."""
    conn = psycopg2.connect(url)
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS trends (
            term TEXT PRIMARY KEY,
            current_volume DOUBLE PRECISION NOT NULL,
            previous_volume DOUBLE PRECISION,
            momentum_pct DOUBLE PRECISION,
            state TEXT,
            source_breakdown JSONB,
            updated_at TIMESTAMPTZ
        )
        """
    )

    rows = [
        (
            rec["term"],
            rec.get("current_volume", 0),
            rec.get("previous_volume"),
            rec.get("momentum_pct"),
            rec.get("state"),
            json.dumps(rec.get("source_breakdown") or {}),
            rec["updated_at"],
        )
        for rec in records
    ]

    execute_values(
        cur,
        """
        INSERT INTO trends (
            term, current_volume, previous_volume, momentum_pct, state, source_breakdown, updated_at
        )
        VALUES %s
        ON CONFLICT (term) DO UPDATE
        SET current_volume = EXCLUDED.current_volume,
            previous_volume = EXCLUDED.previous_volume,
            momentum_pct = EXCLUDED.momentum_pct,
            state = EXCLUDED.state,
            source_breakdown = EXCLUDED.source_breakdown,
            updated_at = EXCLUDED.updated_at
        """,
        rows,
    )
    conn.commit()
    conn.close()


def run():
    spark = get_spark()

    metrics_df = _calculate_metrics(spark)
    rows = metrics_df.toJSON().collect()

    # Normalize JSON to python objects and flatten any Spark timestamp/map types.
    run_time = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    parsed_records: List[Dict] = []
    for row in rows:
        rec = json.loads(row)
        rec["updated_at"] = run_time
        rec["source_breakdown"] = rec.get("source_breakdown") or {}
        parsed_records.append(rec)

    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    _export_json(parsed_records, PROCESSED_DIR / "trends.json")
    _persist_postgres(parsed_records, POSTGRES_URL)
    print("Persisted trends to Postgres")
    print(f"Wrote {len(parsed_records)} trend records to {PROCESSED_DIR}/trends.json")

    spark.stop()


if __name__ == "__main__":
    run()
