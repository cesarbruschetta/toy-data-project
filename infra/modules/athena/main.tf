# ─── Athena Workgroup ─────────────────────────────────────────────────────────

resource "aws_athena_workgroup" "toy_data" {
  name        = "${var.project_name}-workgroup"
  description = "Workgroup for toy-data-project queries — Iceberg raw layer on S3 Tables"

  configuration {
    enforce_workgroup_configuration    = true
    publish_cloudwatch_metrics_enabled = true

    result_configuration {
      output_location = "s3://${var.athena_results_bucket}/query-results/"

      encryption_configuration {
        encryption_option = "SSE_S3"
      }
    }

    bytes_scanned_cutoff_per_query = 1073741824
  }
}

locals {
  # Tabela raw (Iceberg em S3 Tables) — referência totalmente qualificada.
  # Fica no catálogo federado s3tablescatalog, não no AwsDataCatalog padrão.
  iceberg_table = "\"${var.iceberg_catalog}\".\"${var.iceberg_namespace}\".\"${var.iceberg_table}\""
}

# ─── Named Queries — tabela raw (Iceberg) ────────────────────────────────────

resource "aws_athena_named_query" "latest_readings" {
  name        = "latest-sensor-readings"
  workgroup   = aws_athena_workgroup.toy_data.id
  database    = var.iceberg_namespace
  description = "100 most recent sensor readings (Iceberg, last 2 days)"

  query = <<-SQL
    SELECT *
    FROM ${local.iceberg_table}
    WHERE event_ts >= current_timestamp - interval '2' day
    ORDER BY event_ts DESC
    LIMIT 100;
  SQL
}

resource "aws_athena_named_query" "daily_avg" {
  name        = "daily-average-by-sensor"
  workgroup   = aws_athena_workgroup.toy_data.id
  database    = var.iceberg_namespace
  description = "Daily average temperature and humidity per sensor (Iceberg, last 30 days)"

  query = <<-SQL
    SELECT
      date(event_ts)              AS day,
      sensor_id,
      ROUND(AVG(temperature), 2)  AS avg_temperature,
      ROUND(AVG(humidity), 2)     AS avg_humidity,
      ROUND(AVG(heat_index), 2)   AS avg_heat_index,
      ROUND(MIN(temperature), 2)  AS min_temperature,
      ROUND(MAX(temperature), 2)  AS max_temperature,
      COUNT(*)                    AS reading_count
    FROM ${local.iceberg_table}
    WHERE event_ts >= current_timestamp - interval '30' day
    GROUP BY date(event_ts), sensor_id
    ORDER BY day DESC, sensor_id;
  SQL
}

resource "aws_athena_named_query" "hourly_avg" {
  name        = "hourly-average-last-24h"
  workgroup   = aws_athena_workgroup.toy_data.id
  database    = var.iceberg_namespace
  description = "Hourly average for the last 24 hours (Iceberg)"

  query = <<-SQL
    SELECT
      sensor_id,
      date_trunc('hour', event_ts) AS hour,
      ROUND(AVG(temperature), 2)   AS avg_temperature,
      ROUND(AVG(humidity), 2)      AS avg_humidity,
      COUNT(*)                     AS reading_count
    FROM ${local.iceberg_table}
    WHERE event_ts >= current_timestamp - interval '1' day
    GROUP BY sensor_id, date_trunc('hour', event_ts)
    ORDER BY hour DESC, sensor_id;
  SQL
}

resource "aws_athena_named_query" "sensor_list" {
  name        = "active-sensors"
  workgroup   = aws_athena_workgroup.toy_data.id
  database    = var.iceberg_namespace
  description = "Sensors seen in the last 30 days with their last reading (Iceberg)"

  query = <<-SQL
    SELECT
      sensor_id,
      MAX(event_ts)              AS last_seen,
      COUNT(*)                   AS total_readings,
      ROUND(AVG(temperature), 2) AS overall_avg_temp
    FROM ${local.iceberg_table}
    WHERE event_ts >= current_timestamp - interval '30' day
    GROUP BY sensor_id
    ORDER BY last_seen DESC;
  SQL
}

resource "aws_athena_named_query" "iceberg_snapshots" {
  name        = "iceberg-snapshots"
  workgroup   = aws_athena_workgroup.toy_data.id
  database    = var.iceberg_namespace
  description = "Iceberg snapshot history — one snapshot per Slinky run"

  query = <<-SQL
    SELECT committed_at, snapshot_id, operation, summary
    FROM "${var.iceberg_catalog}"."${var.iceberg_namespace}"."${var.iceberg_table}$snapshots"
    ORDER BY committed_at DESC
    LIMIT 50;
  SQL
}

resource "aws_athena_named_query" "daily_ingestion" {
  name        = "daily-ingestion-volume"
  workgroup   = aws_athena_workgroup.toy_data.id
  database    = var.iceberg_namespace
  description = "Readings per day, active sensors and pipeline latency (Iceberg, last 7 days)"

  query = <<-SQL
    SELECT
      date(event_ts)                                          AS day,
      COUNT(*)                                                AS readings,
      COUNT(DISTINCT sensor_id)                               AS sensors,
      ROUND(AVG(date_diff('minute', event_ts, processed_at)), 1) AS avg_latency_min,
      MAX(processed_at)                                       AS last_processed_at
    FROM ${local.iceberg_table}
    WHERE event_ts >= current_timestamp - interval '7' day
    GROUP BY date(event_ts)
    ORDER BY day DESC;
  SQL
}
