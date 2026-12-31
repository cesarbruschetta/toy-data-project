# ─── Job Glue "Slinky" — landing JSON Lines → Iceberg raw (S3 Tables) ────────────────
#
# Incremental via job bookmarks + idempotente via MERGE INTO por message_id.
# Código: jobs/slinky/job.py

locals {
  job_name    = "${var.project_name}-slinky"
  script_key  = "scripts/slinky/job.py"
  assets_root = "s3://${var.glue_assets_bucket_name}"
  # Glue 5.0 grava em <prefixo>/error e <prefixo>/output. Fica sob /aws-glue/
  # porque a policy AWSGlueServiceRole só libera logs nesse caminho.
  log_group_prefix = "/aws-glue/jobs/${local.job_name}"
}

# Log groups do job criados aqui (com tags e retenção) em vez dos padrões
# /aws-glue/jobs/{error,output}, que o Glue cria sem tag e sem expiração.
resource "aws_cloudwatch_log_group" "slinky" {
  for_each = toset(["error", "output"])

  name              = "${local.log_group_prefix}/${each.key}"
  retention_in_days = var.log_retention_days
}

resource "aws_s3_object" "slinky_script" {
  bucket = var.glue_assets_bucket_name
  key    = local.script_key
  source = var.script_path
  etag   = filemd5(var.script_path)
}

resource "aws_glue_job" "slinky" {
  name        = local.job_name
  description = "Converts landing sensor JSON Lines from S3 into the raw Iceberg table on S3 Tables"
  role_arn    = var.glue_role_arn

  glue_version      = "5.0"
  worker_type       = "G.1X"
  number_of_workers = var.number_of_workers
  # FLEX usa capacidade ociosa (~34% mais barato); pode demorar mais para iniciar
  execution_class = var.execution_class
  timeout         = var.timeout_minutes
  max_retries     = 1

  command {
    name            = "glueetl"
    python_version  = "3"
    script_location = "${local.assets_root}/${local.script_key}"
  }

  execution_property {
    # Bookmark + MERGE assumem uma execução por vez
    max_concurrent_runs = 1
  }

  # Sem --enable-metrics e --enable-observability-metrics, de propósito: criam ~124 métricas
  # pagas no CloudWatch por execução, mais caras que o próprio job. Para diagnosticar, use os
  # logs e a Spark UI. (--enable-metrics liga só por estar presente, mesmo com "false".)
  default_arguments = {
    "--job-language"           = "python"
    "--datalake-formats"       = "iceberg"
    "--job-bookmark-option"    = "job-bookmark-enable"
    "--TempDir"                = "${local.assets_root}/temp/"
    "--custom-logGroup-prefix" = local.log_group_prefix
    "--enable-spark-ui"        = "true"
    "--spark-event-logs-path"  = "${local.assets_root}/spark-ui-logs/"

    # Parâmetros do job (lidos via getResolvedOptions)
    "--landing_path"      = var.landing_path
    "--account_id"        = var.aws_account_id
    "--table_bucket_name" = var.table_bucket_name
    "--namespace"         = var.namespace
    "--table_name"        = var.table_name
  }

  # Script no S3 e log groups criados antes de o job poder rodar
  depends_on = [aws_s3_object.slinky_script, aws_cloudwatch_log_group.slinky]
}

# ─── Agendamento ──────────────────────────────────────────────────────────────

resource "aws_glue_trigger" "slinky_schedule" {
  name     = "${local.job_name}-schedule"
  type     = "SCHEDULED"
  schedule = var.schedule_expression
  enabled  = var.schedule_enabled

  start_on_creation = var.schedule_enabled

  actions {
    job_name = aws_glue_job.slinky.name
  }
}
