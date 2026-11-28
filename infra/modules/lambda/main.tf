# ─── Empacotamento dos zips ───────────────────────────────────────────────────
# Só o código vai no pacote: venv, testes e caches locais ficam de fora.
# boto3 já vem no runtime da Lambda — nenhuma dependência externa é empacotada.

locals {
  package_excludes = [
    "__pycache__",
    "**/__pycache__/**",
    "*.pyc",
    ".pytest_cache",
    ".pytest_cache/**",
    ".venv",
    ".venv/**",
    "tests",
    "tests/**",
    "dist",
    "dist/**",
    "requirements.txt",
    "requirements-dev.txt",
  ]

  andy_function_name = "${var.project_name}-andy"
  hamm_function_name = "${var.project_name}-hamm"
}

data "archive_file" "andy" {
  type        = "zip"
  source_dir  = "${var.lambdas_source_dir}/andy"
  output_path = "${path.module}/dist/andy.zip"
  excludes    = local.package_excludes
}

data "archive_file" "hamm" {
  type        = "zip"
  source_dir  = "${var.lambdas_source_dir}/hamm"
  output_path = "${path.module}/dist/hamm.zip"
  excludes    = local.package_excludes
}

# ─── Lambda Andy (producer) ───────────────────────────────────────────────────

# Log group criado ANTES da função: evita que a Lambda o crie implicitamente
# (sem retenção) e o Terraform falhe com "already exists".
resource "aws_cloudwatch_log_group" "andy" {
  name              = "/aws/lambda/${local.andy_function_name}"
  retention_in_days = 14
}

resource "aws_lambda_function" "andy" {
  function_name = local.andy_function_name
  description   = "Receives sensor data via HTTP and publishes to SNS"

  filename         = data.archive_file.andy.output_path
  source_code_hash = data.archive_file.andy.output_base64sha256

  runtime       = "python3.12"
  architectures = ["arm64"] # Graviton: ~20% mais barato, código 100% Python
  handler       = "handler.lambda_handler"
  role          = var.andy_role_arn
  timeout       = 10
  memory_size   = 128

  environment {
    variables = {
      SNS_TOPIC_ARN = var.sns_topic_arn
    }
  }

  logging_config {
    log_format = "Text"
    log_group  = aws_cloudwatch_log_group.andy.name
  }

  tracing_config {
    mode = "Active"
  }
}

# ─── Lambda Hamm (consumer) ───────────────────────────────────────────────────

resource "aws_cloudwatch_log_group" "hamm" {
  name              = "/aws/lambda/${local.hamm_function_name}"
  retention_in_days = 14
}

resource "aws_lambda_function" "hamm" {
  function_name = local.hamm_function_name
  description   = "Drains SQS queue on schedule and writes gzipped JSON Lines to S3 data lake"

  filename         = data.archive_file.hamm.output_path
  source_code_hash = data.archive_file.hamm.output_base64sha256

  runtime       = "python3.12"
  architectures = ["arm64"]
  handler       = "handler.lambda_handler"
  role          = var.hamm_role_arn
  timeout       = 300 # manter < visibility_timeout da fila (360s)
  memory_size   = 256

  # 1 = uma execução por vez. Padrão -1 (sem reserva) porque contas com limite
  # de concorrência 10 não permitem reservar (a AWS exige 10 não reservadas).
  reserved_concurrent_executions = var.hamm_reserved_concurrency

  environment {
    variables = {
      DATA_LAKE_BUCKET     = var.data_lake_bucket_name
      LANDING_PREFIX       = var.landing_prefix
      TOPIC_PREFIX         = var.topic_prefix
      SQS_QUEUE_URL        = var.sqs_queue_url
      SQS_BATCH_SIZE       = "10"
      MAX_MESSAGES_PER_RUN = tostring(var.hamm_max_messages_per_run)
    }
  }

  logging_config {
    log_format = "Text"
    log_group  = aws_cloudwatch_log_group.hamm.name
  }

  tracing_config {
    mode = "Active"
  }
}

# ─── EventBridge — agenda a Hamm para drenar a fila ──────────────────────────

resource "aws_cloudwatch_event_rule" "hamm_schedule" {
  name                = "${var.project_name}-hamm-schedule"
  description         = "Triggers Hamm Lambda to drain SQS queue on a schedule"
  schedule_expression = var.hamm_schedule_expression
}

resource "aws_cloudwatch_event_target" "hamm_schedule_target" {
  rule      = aws_cloudwatch_event_rule.hamm_schedule.name
  target_id = "HammLambda"
  arn       = aws_lambda_function.hamm.arn

  retry_policy {
    maximum_retry_attempts       = 2
    maximum_event_age_in_seconds = 3600
  }
}

resource "aws_lambda_permission" "eventbridge_invoke_hamm" {
  statement_id  = "AllowEventBridgeInvoke"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.hamm.function_name
  principal     = "events.amazonaws.com"
  source_arn    = aws_cloudwatch_event_rule.hamm_schedule.arn
}
