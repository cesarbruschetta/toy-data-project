"""
Slinky — AWS Glue job: landing JSON Lines (S3) → tabela raw Apache Iceberg (S3 Tables).

Lê os arquivos JSON Lines gravados pela Lambda Hamm na landing
    s3://<data-lake>/landing/toydata-topic-temperature-v1/dt=YYYY-MM-DD/*.jsonl[.gz]
normaliza o schema e grava na tabela Iceberg (camada raw, base das consultas)
    s3tablescatalog/<table-bucket>.<namespace>.<table>
particionada por dia (`days(event_ts)`).

Incremental + idempotente:
- Job bookmarks do Glue garantem que cada execução lê só os arquivos novos.
- O MERGE INTO (insert-only) pelo `message_id` garante que reprocessar arquivos
  (ex.: após `reset-job-bookmark`) ou receber duplicatas do SQS não duplica linhas.

A transformação fica em funções puras (`normalize`, `build_*_sql`) para poder
ser testada sem o runtime do Glue — `awsglue` só é importado dentro de `main()`.
"""

import sys

from pyspark.sql import DataFrame
from pyspark.sql import functions as F

NUMERIC_COLUMNS = ["temperature", "humidity", "heat_index", "pressure", "altitude", "temperature_bmp"]

# Schema da tabela Iceberg. A tabela é criada pelo Terraform
# (infra/modules/s3_tables — aws_s3tables_table, para ter tags e ser gerenciada como
# infraestrutura); mantenha as duas definições iguais. O CREATE abaixo só é usado
# quando a tabela ainda não existe (ex.: testes locais).
TABLE_COLUMNS = [
    ("message_id", "string"),
    ("sensor_id", "string"),
    *[(c, "double") for c in NUMERIC_COLUMNS],
    ("event_ts", "timestamp"),
    ("ingested_at", "timestamp"),
    ("processed_at", "timestamp"),
]

CATALOG = "s3tables"

# O Terraform não declara spec de partição — o job garante a partição por dia
PARTITION_FIELD = "days(event_ts)"

TABLE_PROPERTIES = {
    "write.parquet.compression-codec": "zstd",
    "write.distribution-mode": "hash",
}


def iceberg_spark_conf(account_id: str, table_bucket: str) -> list[tuple[str, str]]:
    """Configuração do Spark para acessar S3 Tables via integração com o Glue Data Catalog."""
    return [
        ("spark.sql.extensions", "org.apache.iceberg.spark.extensions.IcebergSparkSessionExtensions"),
        (f"spark.sql.catalog.{CATALOG}", "org.apache.iceberg.spark.SparkCatalog"),
        (f"spark.sql.catalog.{CATALOG}.catalog-impl", "org.apache.iceberg.aws.glue.GlueCatalog"),
        (f"spark.sql.catalog.{CATALOG}.glue.id", f"{account_id}:s3tablescatalog/{table_bucket}"),
        (f"spark.sql.catalog.{CATALOG}.warehouse", f"s3://{table_bucket}/warehouse/"),
        ("spark.sql.session.timeZone", "UTC"),
    ]


def table_identifier(namespace: str, table: str) -> str:
    return f"{CATALOG}.{namespace}.{table}"


def build_create_table_sql(identifier: str) -> str:
    columns = ",\n  ".join(f"{name} {dtype}" for name, dtype in TABLE_COLUMNS)
    return f"""
CREATE TABLE IF NOT EXISTS {identifier} (
  {columns}
)
USING iceberg
PARTITIONED BY ({PARTITION_FIELD})
TBLPROPERTIES (
  'format-version' = '2',
  {_properties_sql()}
)
""".strip()


def _properties_sql() -> str:
    return ",\n  ".join(f"'{k}' = '{v}'" for k, v in TABLE_PROPERTIES.items())


def build_add_partition_sql(identifier: str) -> str:
    return f"ALTER TABLE {identifier} ADD PARTITION FIELD {PARTITION_FIELD}"


def build_set_properties_sql(identifier: str) -> str:
    return f"ALTER TABLE {identifier} SET TBLPROPERTIES (\n  {_properties_sql()}\n)"


def has_partition_field(describe_rows: list[tuple[str, str]]) -> bool:
    """Verifica, na saída do DESCRIBE TABLE, se a partição por dia já existe."""
    return any(
        (col or "").startswith("Part ") and (dtype or "").strip() == PARTITION_FIELD
        for col, dtype in describe_rows
    )


def ensure_table_layout(spark, identifier: str) -> None:
    """
    Garante que a tabela existe, está particionada por dia e com as propriedades
    de escrita esperadas. Idempotente — seguro rodar a cada execução.
    """
    spark.sql(build_create_table_sql(identifier))
    rows = [(r["col_name"], r["data_type"]) for r in spark.sql(f"DESCRIBE TABLE {identifier}").collect()]
    if not has_partition_field(rows):
        spark.sql(build_add_partition_sql(identifier))
    spark.sql(build_set_properties_sql(identifier))


def build_merge_sql(identifier: str, source_view: str, min_ts: str, max_ts: str) -> str:
    # O intervalo de event_ts restringe a leitura da tabela destino às partições
    # tocadas pelo lote (partition pruning) — sem isso o MERGE varre a tabela toda.
    return f"""
MERGE INTO {identifier} t
USING {source_view} s
ON  t.message_id = s.message_id
AND t.event_ts = s.event_ts
AND t.event_ts BETWEEN TIMESTAMP '{min_ts}' AND TIMESTAMP '{max_ts}'
WHEN NOT MATCHED THEN INSERT *
""".strip()


def normalize(df: DataFrame) -> DataFrame:
    """
    Converte registros da landing (JSON) no schema da tabela Iceberg.

    - Colunas opcionais ausentes viram NULL.
    - `message_id` ausente (registros anteriores a essa versão da Andy) é
      derivado por hash do conteúdo — determinístico, então reprocessar não duplica.
    - Registros sem sensor_id ou timestamp válido são descartados.
    - Duplicatas dentro do lote são removidas.
    """
    for col in NUMERIC_COLUMNS:
        if col not in df.columns:
            df = df.withColumn(col, F.lit(None).cast("double"))
    for col, dtype in [("message_id", "string"), ("ingested_at", "string"), ("timestamp", "long"), ("sensor_id", "string")]:
        if col not in df.columns:
            df = df.withColumn(col, F.lit(None).cast(dtype))

    ts_ms = F.col("timestamp").cast("long")
    fallback_id = F.sha2(
        F.concat_ws(
            "|",
            F.col("sensor_id").cast("string"),
            ts_ms.cast("string"),
            *[F.col(c).cast("string") for c in NUMERIC_COLUMNS],
        ),
        256,
    )

    out = df.select(
        F.coalesce(F.col("message_id").cast("string"), fallback_id).alias("message_id"),
        F.col("sensor_id").cast("string").alias("sensor_id"),
        *[F.col(c).cast("double").alias(c) for c in NUMERIC_COLUMNS],
        F.expr("timestamp_millis(CAST(`timestamp` AS BIGINT))").alias("event_ts"),
        F.col("ingested_at").cast("timestamp").alias("ingested_at"),
        F.current_timestamp().alias("processed_at"),
    )

    return out.filter(F.col("sensor_id").isNotNull() & F.col("event_ts").isNotNull()).dropDuplicates(["message_id"])


def timestamp_bounds(df: DataFrame) -> tuple[str, str]:
    """Menor e maior event_ts do lote, formatados como literal SQL em UTC."""
    fmt = "yyyy-MM-dd HH:mm:ss.SSSSSS"
    row = df.agg(
        F.date_format(F.min("event_ts"), fmt).alias("min_ts"),
        F.date_format(F.max("event_ts"), fmt).alias("max_ts"),
    ).first()
    return row["min_ts"], row["max_ts"]


def main() -> None:
    from awsglue.context import GlueContext
    from awsglue.job import Job
    from awsglue.utils import getResolvedOptions
    from pyspark.conf import SparkConf
    from pyspark.context import SparkContext

    args = getResolvedOptions(
        sys.argv,
        ["JOB_NAME", "landing_path", "account_id", "table_bucket_name", "namespace", "table_name"],
    )

    conf = SparkConf().setAll(iceberg_spark_conf(args["account_id"], args["table_bucket_name"]))
    sc = SparkContext.getOrCreate(conf=conf)
    glue_context = GlueContext(sc)
    spark = glue_context.spark_session
    logger = glue_context.get_logger()

    job = Job(glue_context)
    job.init(args["JOB_NAME"], args)

    identifier = table_identifier(args["namespace"], args["table_name"])
    ensure_table_layout(spark, identifier)

    # transformation_ctx habilita o job bookmark: só arquivos ainda não lidos
    # O bookmark é guardado por transformation_ctx — trocar o nome zera o bookmark
    landing = glue_context.create_dynamic_frame.from_options(
        connection_type="s3",
        connection_options={"paths": [args["landing_path"]], "recurse": True, "groupFiles": "inPartition"},
        format="json",
        transformation_ctx="landing_sensor_readings",
    )

    if landing.count() == 0:
        logger.info("Nenhum arquivo novo em %s — nada a fazer" % args["landing_path"])
        job.commit()
        return

    # JSON pode trazer o mesmo campo como int e double — resolve para um tipo só
    present = {f.name for f in landing.schema().fields}
    specs = [(c, "cast:double") for c in NUMERIC_COLUMNS if c in present]
    if "timestamp" in present:
        specs.append(("timestamp", "cast:long"))
    if specs:
        landing = landing.resolveChoice(specs=specs)

    batch = normalize(landing.toDF()).cache()
    rows = batch.count()

    if rows == 0:
        logger.warn("Arquivos novos sem registros válidos — nada gravado")
        job.commit()
        return

    min_ts, max_ts = timestamp_bounds(batch)
    batch.createOrReplaceTempView("incoming_sensor_readings")
    spark.sql(build_merge_sql(identifier, "incoming_sensor_readings", min_ts, max_ts))

    logger.info(f"MERGE concluído em {identifier} | registros no lote={rows} | intervalo={min_ts} → {max_ts}")
    job.commit()


if __name__ == "__main__":
    main()
