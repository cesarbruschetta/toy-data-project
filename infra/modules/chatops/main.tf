# ─── ChatOps — bot "Etch" no Slack ───────────────────────────────────────────
#
#   Slack (DM) ──HTTPS──► Function URL ──► etch-receiver ──async──► etch-worker
#                                          (assinatura,            (DynamoDB hot path
#                                           allowlist, < 1s)        + matplotlib → PNG)
#
# Segredos (token do bot e signing secret) ficam no SSM Parameter Store como
# SecureString e são criados FORA do Terraform (aws ssm put-parameter), para
# nunca passarem pelo state nem pelo repositório. O Terraform só referencia os nomes.
#
# Código: lambdas/etch   ·   Layer: lambdas/etch/build_layer.sh

locals {
  receiver_name = "${var.project_name}-etch-receiver"
  worker_name   = "${var.project_name}-etch-worker"

  signing_secret_param = "/${var.project_name}/etch/slack-signing-secret"
  bot_token_param      = "/${var.project_name}/etch/slack-bot-token"
  param_arn_prefix     = "arn:aws:ssm:${var.aws_region}:${var.aws_account_id}:parameter"

  etch_source_dir = "${var.lambdas_source_dir}/etch"
  layer_zip       = "${local.etch_source_dir}/dist/etch-layer.zip"
}

# ─── Pacotes ──────────────────────────────────────────────────────────────────

data "archive_file" "etch" {
  type        = "zip"
  source_dir  = local.etch_source_dir
  output_path = "${path.module}/dist/etch.zip"
  excludes = [
    "__pycache__", "**/__pycache__/**", "*.pyc",
    ".pytest_cache", ".pytest_cache/**", ".venv", ".venv/**",
    "tests", "tests/**", "build", "build/**", "dist", "dist/**",
    "requirements.txt", "requirements-dev.txt", "requirements-layer.txt", "build_layer.sh",
  ]
}

resource "aws_lambda_layer_version" "etch_deps" {
  layer_name               = "${var.project_name}-etch-deps"
  description              = "matplotlib + tzdata for the Etch worker (arm64, Python 3.12)"
  filename                 = local.layer_zip
  source_code_hash         = fileexists(local.layer_zip) ? filebase64sha256(local.layer_zip) : null
  compatible_runtimes      = ["python3.12"]
  compatible_architectures = ["arm64"]

  lifecycle {
    precondition {
      condition     = fileexists(local.layer_zip)
      error_message = "Layer do Etch não encontrada. Rode antes: make lambda-build-layer-etch"
    }
  }
}

# ─── IAM ──────────────────────────────────────────────────────────────────────

data "aws_iam_policy_document" "lambda_assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "receiver" {
  name               = "${local.receiver_name}-role"
  assume_role_policy = data.aws_iam_policy_document.lambda_assume.json
}

resource "aws_iam_role_policy_attachment" "receiver_logs" {
  role       = aws_iam_role.receiver.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

resource "aws_iam_role_policy" "receiver" {
  name = "etch-receiver"
  role = aws_iam_role.receiver.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        # SecureString com a chave gerenciada aws/ssm: a key policy já libera o
        # decrypt via SSM na própria conta, então basta o GetParameter
        Sid      = "ReadSigningSecret"
        Effect   = "Allow"
        Action   = "ssm:GetParameter"
        Resource = "${local.param_arn_prefix}${local.signing_secret_param}"
      },
      {
        Sid      = "InvokeWorker"
        Effect   = "Allow"
        Action   = "lambda:InvokeFunction"
        Resource = aws_lambda_function.worker.arn
      }
    ]
  })
}

resource "aws_iam_role" "worker" {
  name               = "${local.worker_name}-role"
  assume_role_policy = data.aws_iam_policy_document.lambda_assume.json
}

resource "aws_iam_role_policy_attachment" "worker_logs" {
  role       = aws_iam_role.worker.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

resource "aws_iam_role_policy" "worker" {
  name = "etch-worker"
  role = aws_iam_role.worker.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid      = "ReadBotToken"
        Effect   = "Allow"
        Action   = "ssm:GetParameter"
        Resource = "${local.param_arn_prefix}${local.bot_token_param}"
      },
      {
        Sid      = "ReadHotTable"
        Effect   = "Allow"
        Action   = ["dynamodb:Query", "dynamodb:Scan"]
        Resource = var.hot_table_arn
      }
    ]
  })
}

# ─── Lambda worker ────────────────────────────────────────────────────────────

resource "aws_cloudwatch_log_group" "worker" {
  name              = "/aws/lambda/${local.worker_name}"
  retention_in_days = 14
}

resource "aws_lambda_function" "worker" {
  function_name = local.worker_name
  description   = "Etch: runs Slack DM commands, renders charts from the DynamoDB hot path"

  filename         = data.archive_file.etch.output_path
  source_code_hash = data.archive_file.etch.output_base64sha256
  layers           = [aws_lambda_layer_version.etch_deps.arn]

  runtime       = "python3.12"
  architectures = ["arm64"]
  handler       = "worker.lambda_handler"
  role          = aws_iam_role.worker.arn
  timeout       = 30
  memory_size   = 1024 # mais memória = mais CPU: matplotlib renderiza bem mais rápido

  environment {
    variables = {
      HOT_TABLE_NAME        = var.hot_table_name
      SLACK_BOT_TOKEN_PARAM = local.bot_token_param
      DISPLAY_TIMEZONE      = var.display_timezone
      MPLCONFIGDIR          = "/tmp/matplotlib" # único diretório gravável na Lambda
    }
  }

  logging_config {
    log_format = "Text"
    log_group  = aws_cloudwatch_log_group.worker.name
  }

  tracing_config {
    mode = "Active"
  }
}

# Invocação assíncrona sem retentativa: retentar duplicaria a resposta no Slack
resource "aws_lambda_function_event_invoke_config" "worker" {
  function_name                = aws_lambda_function.worker.function_name
  maximum_retry_attempts       = 0
  maximum_event_age_in_seconds = 300
}

# ─── Lambda receiver + Function URL ──────────────────────────────────────────

resource "aws_cloudwatch_log_group" "receiver" {
  name              = "/aws/lambda/${local.receiver_name}"
  retention_in_days = 14
}

resource "aws_lambda_function" "receiver" {
  function_name = local.receiver_name
  description   = "Etch: public Slack Events endpoint (signature check, owner allowlist, async dispatch)"

  filename         = data.archive_file.etch.output_path
  source_code_hash = data.archive_file.etch.output_base64sha256

  runtime       = "python3.12"
  architectures = ["arm64"]
  handler       = "receiver.lambda_handler"
  role          = aws_iam_role.receiver.arn
  timeout       = 10
  memory_size   = 256

  environment {
    variables = {
      SLACK_SIGNING_SECRET_PARAM = local.signing_secret_param
      WORKER_FUNCTION_NAME       = aws_lambda_function.worker.function_name
      ALLOWED_TEAM_ID            = var.slack_team_id
      ALLOWED_USER_IDS           = join(",", var.slack_allowed_user_ids)
    }
  }

  logging_config {
    log_format = "Text"
    log_group  = aws_cloudwatch_log_group.receiver.name
  }

  tracing_config {
    mode = "Active"
  }
}

# URL pública: a autenticação é a assinatura HMAC do Slack, validada no código
resource "aws_lambda_function_url" "receiver" {
  function_name      = aws_lambda_function.receiver.function_name
  authorization_type = "NONE"
}

resource "aws_lambda_permission" "receiver_url" {
  statement_id           = "AllowPublicFunctionUrl"
  action                 = "lambda:InvokeFunctionUrl"
  function_name          = aws_lambda_function.receiver.function_name
  principal              = "*"
  function_url_auth_type = "NONE"
}

# Exigido para Function URLs públicas; restrito a chamadas que passam pela URL
resource "aws_lambda_permission" "receiver_invoke_via_url" {
  statement_id             = "AllowInvokeViaFunctionUrl"
  action                   = "lambda:InvokeFunction"
  function_name            = aws_lambda_function.receiver.function_name
  principal                = "*"
  invoked_via_function_url = true
}
