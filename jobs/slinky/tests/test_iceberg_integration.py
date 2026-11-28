"""
Teste de integração: CREATE TABLE + MERGE do Slinky contra um Iceberg real.

Usa um catálogo Iceberg do tipo hadoop em diretório temporário, registrado com o
mesmo nome (`s3tables`) usado em produção — assim o SQL testado é exatamente o
SQL que o job executa. Só roda onde o runtime do Iceberg está disponível
(imagem oficial do Glue 5.0 — veja `make job-test-slinky`).
"""

import glob
import json

import pytest

pytest.importorskip("pyspark")

ICEBERG_JARS = glob.glob("/usr/share/aws/iceberg/lib/iceberg-spark-runtime-3.5_*.jar")
if not ICEBERG_JARS:
    pytest.skip("Iceberg Spark runtime não encontrado (rode na imagem do Glue)", allow_module_level=True)

from pyspark.sql import SparkSession  # noqa: E402

from slinky.job import (  # noqa: E402
    CATALOG,
    TABLE_COLUMNS,
    build_create_table_sql,
    build_merge_sql,
    ensure_table_layout,
    normalize,
    table_identifier,
    timestamp_bounds,
)


@pytest.fixture(scope="module")
def spark(tmp_path_factory):
    warehouse = tmp_path_factory.mktemp("warehouse")
    session = (
        SparkSession.builder.master("local[1]")
        .appName("slinky-iceberg-it")
        .config("spark.jars", ICEBERG_JARS[0])
        .config("spark.sql.extensions", "org.apache.iceberg.spark.extensions.IcebergSparkSessionExtensions")
        .config(f"spark.sql.catalog.{CATALOG}", "org.apache.iceberg.spark.SparkCatalog")
        .config(f"spark.sql.catalog.{CATALOG}.type", "hadoop")
        .config(f"spark.sql.catalog.{CATALOG}.warehouse", str(warehouse))
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.ui.enabled", "false")
        .getOrCreate()
    )
    yield session
    session.stop()


TABLE = table_identifier("raw", "sensor_readings")


def _run_batch(spark, records):
    """Reproduz o fluxo do main(): normalize → bounds → MERGE."""
    df = spark.read.json(spark.sparkContext.parallelize([json.dumps(r) for r in records]))
    batch = normalize(df).cache()
    min_ts, max_ts = timestamp_bounds(batch)
    batch.createOrReplaceTempView("incoming_sensor_readings")
    spark.sql(build_merge_sql(TABLE, "incoming_sensor_readings", min_ts, max_ts))


def _rec(message_id, ts, temp=24.5):
    return {"message_id": message_id, "sensor_id": "buzz", "temperature": temp, "humidity": 60.0,
            "heat_index": 27.0, "timestamp": ts, "ingested_at": "2023-11-14T23:00:00+00:00"}


def test_create_merge_and_idempotency(spark):
    spark.sql(f"CREATE NAMESPACE IF NOT EXISTS {CATALOG}.raw")
    spark.sql(build_create_table_sql(TABLE))
    spark.sql(build_create_table_sql(TABLE))  # IF NOT EXISTS: segunda execução é no-op

    day1, day2 = 1700000000000, 1700086400000  # 2023-11-14 e 2023-11-15
    _run_batch(spark, [_rec("a", day1), _rec("b", day1), _rec("c", day2)])
    assert spark.table(TABLE).count() == 3

    # Reprocessar o mesmo lote (ex.: reset de bookmark) não duplica
    _run_batch(spark, [_rec("a", day1), _rec("b", day1), _rec("c", day2)])
    assert spark.table(TABLE).count() == 3

    # Lote novo com uma duplicata e um registro novo → só o novo entra
    _run_batch(spark, [_rec("c", day2), _rec("d", day2)])
    assert sorted(r.message_id for r in spark.table(TABLE).collect()) == ["a", "b", "c", "d"]


def test_table_is_partitioned_by_day(spark):
    partitions = spark.sql(f"SELECT partition FROM {TABLE}.partitions").collect()
    days = sorted(str(p.partition.event_ts_day) for p in partitions)
    assert days == ["2023-11-14", "2023-11-15"]


def test_insert_only_merge_does_not_rewrite_files(spark):
    """MERGE só com WHEN NOT MATCHED gera snapshots 'append' — nunca reescreve dados existentes."""
    ops = {r.operation for r in spark.sql(f"SELECT operation FROM {TABLE}.snapshots").collect()}
    assert ops <= {"append"}, ops


def test_ensure_layout_partitions_table_created_by_terraform(spark):
    """
    Simula a tabela criada pelo Terraform (schema, sem partição): o job deve
    adicionar days(event_ts) antes de gravar, e rodar de novo não muda nada.
    """
    ident = table_identifier("raw", "tf_created")
    columns = ", ".join(f"{n} {t}" for n, t in TABLE_COLUMNS)
    spark.sql(f"CREATE NAMESPACE IF NOT EXISTS {CATALOG}.raw")
    spark.sql(f"CREATE TABLE {ident} ({columns}) USING iceberg")

    ensure_table_layout(spark, ident)
    ensure_table_layout(spark, ident)  # idempotente

    df = spark.read.json(spark.sparkContext.parallelize([json.dumps(_rec("x", 1700000000000))]))
    batch = normalize(df)
    min_ts, max_ts = timestamp_bounds(batch)
    batch.createOrReplaceTempView("incoming_tf")
    spark.sql(build_merge_sql(ident, "incoming_tf", min_ts, max_ts))

    parts = [str(r.partition.event_ts_day) for r in spark.sql(f"SELECT partition FROM {ident}.partitions").collect()]
    assert parts == ["2023-11-14"]
    props = {r.key: r.value for r in spark.sql(f"SHOW TBLPROPERTIES {ident}").collect()}
    assert props["write.parquet.compression-codec"] == "zstd"
