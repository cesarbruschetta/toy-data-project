"""
Testes da transformação do job Slinky (landing JSON → Iceberg raw).

Rodam com PySpark local — não precisam do runtime do Glue nem de AWS.
Execute dentro da imagem oficial do Glue (veja `make job-test-slinky`).
"""

import json

import pytest

pyspark = pytest.importorskip("pyspark")

from pyspark.sql import SparkSession  # noqa: E402

from slinky.job import (  # noqa: E402
    TABLE_COLUMNS,
    build_add_partition_sql,
    build_create_table_sql,
    has_partition_field,
    build_merge_sql,
    iceberg_spark_conf,
    normalize,
    timestamp_bounds,
)


@pytest.fixture(scope="module")
def spark():
    session = (
        SparkSession.builder.master("local[1]")
        .appName("slinky-tests")
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.ui.enabled", "false")
        .getOrCreate()
    )
    yield session
    session.stop()


def _df(spark, records):
    return spark.read.json(spark.sparkContext.parallelize([json.dumps(r) for r in records]))


BASE = {"sensor_id": "buzz", "temperature": 24.5, "humidity": 65.0, "heat_index": 27.75, "timestamp": 1700000000000}


def test_output_schema_matches_table_columns(spark):
    out = normalize(_df(spark, [{**BASE, "message_id": "a", "ingested_at": "2023-11-14T22:13:20+00:00"}]))
    assert [(f.name, f.dataType.simpleString()) for f in out.schema.fields] == TABLE_COLUMNS


def test_event_ts_from_epoch_millis(spark):
    row = normalize(_df(spark, [{**BASE, "message_id": "a"}])).first()
    assert row["event_ts"].strftime("%Y-%m-%d %H:%M:%S") == "2023-11-14 22:13:20"


def test_missing_optional_columns_become_null(spark):
    row = normalize(_df(spark, [{**BASE, "message_id": "a"}])).first()
    assert row["pressure"] is None and row["altitude"] is None and row["temperature_bmp"] is None


def test_integer_values_cast_to_double(spark):
    row = normalize(_df(spark, [{**BASE, "message_id": "a", "temperature": 25}])).first()
    assert row["temperature"] == 25.0


def test_fallback_message_id_is_deterministic(spark):
    legacy = [BASE, BASE]  # registros antigos, sem message_id, idênticos
    out = normalize(_df(spark, legacy)).collect()
    assert len(out) == 1
    again = normalize(_df(spark, [BASE])).first()
    assert out[0]["message_id"] == again["message_id"]
    assert len(out[0]["message_id"]) == 64  # sha256 hex


def test_duplicates_by_message_id_removed(spark):
    out = normalize(_df(spark, [{**BASE, "message_id": "x"}, {**BASE, "message_id": "x"}, {**BASE, "message_id": "y"}]))
    assert sorted(r["message_id"] for r in out.collect()) == ["x", "y"]


def test_invalid_records_dropped(spark):
    records = [
        {**BASE, "message_id": "ok"},
        {**{k: v for k, v in BASE.items() if k != "sensor_id"}, "message_id": "no-sensor"},
        {**{k: v for k, v in BASE.items() if k != "timestamp"}, "message_id": "no-ts"},
    ]
    assert [r["message_id"] for r in normalize(_df(spark, records)).collect()] == ["ok"]


def test_timestamp_bounds(spark):
    out = normalize(_df(spark, [{**BASE, "message_id": "a"}, {**BASE, "message_id": "b", "timestamp": 1700000001500}]))
    assert timestamp_bounds(out) == ("2023-11-14 22:13:20.000000", "2023-11-14 22:13:21.500000")


def test_create_table_sql_is_partitioned_by_day():
    sql = build_create_table_sql("s3tables.raw.sensor_readings")
    assert "CREATE TABLE IF NOT EXISTS s3tables.raw.sensor_readings" in sql
    assert "PARTITIONED BY (days(event_ts))" in sql
    for name, dtype in TABLE_COLUMNS:
        assert f"{name} {dtype}" in sql


def test_merge_sql_is_insert_only_with_pruning():
    sql = build_merge_sql("s3tables.raw.sensor_readings", "incoming", "2023-11-14 00:00:00.000000", "2023-11-15 00:00:00.000000")
    assert "WHEN NOT MATCHED THEN INSERT *" in sql
    assert "WHEN MATCHED" not in sql
    assert "BETWEEN TIMESTAMP '2023-11-14 00:00:00.000000' AND TIMESTAMP '2023-11-15 00:00:00.000000'" in sql


def test_spark_conf_points_to_s3tables_catalog():
    conf = dict(iceberg_spark_conf("123456789012", "my-bucket"))
    assert conf["spark.sql.catalog.s3tables.glue.id"] == "123456789012:s3tablescatalog/my-bucket"
    assert conf["spark.sql.catalog.s3tables.catalog-impl"] == "org.apache.iceberg.aws.glue.GlueCatalog"


def test_has_partition_field_detects_day_partition():
    partitioned = [("message_id", "string"), ("", ""), ("# Partitioning", ""), ("Part 0", "days(event_ts)")]
    unpartitioned = [("message_id", "string"), ("", ""), ("# Partitioning", ""), ("Not partitioned", "")]
    assert has_partition_field(partitioned)
    assert not has_partition_field(unpartitioned)


def test_add_partition_sql():
    assert build_add_partition_sql("s3tables.raw.t") == "ALTER TABLE s3tables.raw.t ADD PARTITION FIELD days(event_ts)"
