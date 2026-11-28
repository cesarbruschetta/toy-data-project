# ─── S3 Tables (Apache Iceberg gerenciado) — camada raw (consultas) ──────────────────
#
# O job Glue "Slinky" converte os JSON Lines da landing (bucket data lake) na
# tabela Iceberg raw dentro deste table bucket — é ela que o Athena consulta. S3 Tables cuida automaticamente de:
#   - compactação de arquivos pequenos (essencial: cada execução gera arquivos pequenos)
#   - expiração de snapshots
#   - remoção de arquivos não referenciados (configurado abaixo)
#
# A TABELA é criada aqui (schema + tags). O recurso aws_s3tables_table não
# declara spec de partição — o job Slinky adiciona days(event_ts) na 1ª execução.
#
# Docs: https://docs.aws.amazon.com/AmazonS3/latest/userguide/s3-tables.html

resource "aws_s3tables_table_bucket" "lakehouse" {
  name = "${var.project_name}-lakehouse"

  maintenance_configuration = {
    iceberg_unreferenced_file_removal = {
      status = "enabled"
      settings = {
        unreferenced_days = 3
        non_current_days  = 7
      }
    }
  }
}

# ─── Namespace (equivalente a database no Glue/Athena) ───────────────────────

resource "aws_s3tables_namespace" "raw" {
  namespace        = var.namespace
  table_bucket_arn = aws_s3tables_table_bucket.lakehouse.arn
}

# ─── Tabela Iceberg raw.sensor_readings ──────────────────────────────────────
# Mantenha o schema igual a TABLE_COLUMNS em jobs/slinky/job.py.
# timestamptz = timestamp com fuso (UTC), equivalente ao TimestampType do Spark.

locals {
  sensor_readings_schema = [
    { name = "message_id", type = "string" },
    { name = "sensor_id", type = "string" },
    { name = "temperature", type = "double" },
    { name = "humidity", type = "double" },
    { name = "heat_index", type = "double" },
    { name = "pressure", type = "double" },
    { name = "altitude", type = "double" },
    { name = "temperature_bmp", type = "double" },
    { name = "event_ts", type = "timestamptz" },
    { name = "ingested_at", type = "timestamptz" },
    { name = "processed_at", type = "timestamptz" },
  ]
}

resource "aws_s3tables_table" "sensor_readings" {
  name             = var.table_name
  namespace        = aws_s3tables_namespace.raw.namespace
  table_bucket_arn = aws_s3tables_table_bucket.lakehouse.arn
  format           = "ICEBERG"

  metadata {
    iceberg {
      schema {
        dynamic "field" {
          for_each = local.sensor_readings_schema
          content {
            name     = field.value.name
            type     = field.value.type
            required = false
          }
        }
      }
    }
  }

  lifecycle {
    # O schema só é usado na criação. Depois disso quem evolui a tabela é o Iceberg
    # (job Slinky); mudar este bloco forçaria recriar a tabela e perder os dados.
    ignore_changes = [metadata]
  }
}

# ─── Integração S3 Tables ↔ Glue Data Catalog (modo IAM, sem Lake Formation) ─
#
# Cria o catálogo federado `s3tablescatalog`, que expõe todos os table buckets
# da conta/região no Glue Data Catalog — é assim que Glue ETL e Athena enxergam
# as tabelas. É um recurso ÚNICO por conta+região.
#
# Se a integração já foi habilitada pelo console, importe em vez de criar:
#   terraform import 'module.s3_tables.aws_glue_catalog.s3tables[0]' s3tablescatalog
# ou desabilite com enable_catalog_integration = false.
#
# Docs: https://docs.aws.amazon.com/glue/latest/dg/enable-s3-tables-catalog-integration.html

resource "aws_glue_catalog" "s3tables" {
  count = var.enable_catalog_integration ? 1 : 0

  name        = "s3tablescatalog"
  description = "Federated catalog for S3 Tables (IAM access mode)"

  federated_catalog {
    identifier      = "arn:aws:s3tables:${var.aws_region}:${var.aws_account_id}:bucket/*"
    connection_name = "aws:s3tables"
  }

  create_database_default_permissions {
    permissions = ["ALL"]
    principal {
      data_lake_principal_identifier = "IAM_ALLOWED_PRINCIPALS"
    }
  }

  create_table_default_permissions {
    permissions = ["ALL"]
    principal {
      data_lake_principal_identifier = "IAM_ALLOWED_PRINCIPALS"
    }
  }
}
