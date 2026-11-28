# ─── SNS Topic ───────────────────────────────────────────────────────────────

resource "aws_sns_topic" "temperature" {
  name = "${var.project_name}-temperature"
}

# Sem topic policy customizada: a role da Andy já recebe sns:Publish via IAM
# (identity-based), o que basta para publicar em um tópico da mesma conta.

# ─── SQS Dead Letter Queue ───────────────────────────────────────────────────

resource "aws_sqs_queue" "temperature_dlq" {
  name = "${var.project_name}-temperature-dlq"

  # Mensagens ficam na DLQ por 14 dias para análise
  message_retention_seconds = 1209600

  sqs_managed_sse_enabled = true
}

# ─── SQS Queue principal ─────────────────────────────────────────────────────

resource "aws_sqs_queue" "temperature" {
  name = "${var.project_name}-temperature-queue"

  # Visibility timeout maior que o timeout da Lambda Hamm (300s)
  visibility_timeout_seconds = 360

  # Mensagens ficam na fila por 7 dias se não processadas
  message_retention_seconds = 604800

  delay_seconds = 0

  sqs_managed_sse_enabled = true

  redrive_policy = jsonencode({
    deadLetterTargetArn = aws_sqs_queue.temperature_dlq.arn
    # Após 3 tentativas falhas, vai para DLQ
    maxReceiveCount = 3
  })
}

resource "aws_sqs_queue_policy" "temperature" {
  queue_url = aws_sqs_queue.temperature.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid    = "AllowSNSToSendMessage"
        Effect = "Allow"
        Principal = {
          Service = "sns.amazonaws.com"
        }
        Action   = "sqs:SendMessage"
        Resource = aws_sqs_queue.temperature.arn
        Condition = {
          ArnEquals = {
            "aws:SourceArn" = aws_sns_topic.temperature.arn
          }
        }
      }
    ]
  })
}

# ─── SNS → SQS Subscription ──────────────────────────────────────────────────

resource "aws_sns_topic_subscription" "temperature_to_sqs" {
  topic_arn = aws_sns_topic.temperature.arn
  protocol  = "sqs"
  endpoint  = aws_sqs_queue.temperature.arn

  # Entrega a mensagem raw (sem envelope SNS) para a SQS
  raw_message_delivery = true
}

# ─── Caminho quente (hot path): SNS → SQS → Lambda Bullseye → DynamoDB ──────
# Segunda assinatura do mesmo tópico (fan-out): o pipeline em lote não muda.

resource "aws_sqs_queue" "hot_path_dlq" {
  name                      = "${var.project_name}-hot-path-dlq"
  message_retention_seconds = 1209600 # 14 dias
  sqs_managed_sse_enabled   = true
}

resource "aws_sqs_queue" "hot_path" {
  name = "${var.project_name}-hot-path-queue"

  # AWS recomenda visibility timeout >= 6x o timeout da Lambda consumidora (30s)
  visibility_timeout_seconds = 180
  # Dado quente só interessa enquanto é recente
  message_retention_seconds = 86400
  sqs_managed_sse_enabled   = true

  redrive_policy = jsonencode({
    deadLetterTargetArn = aws_sqs_queue.hot_path_dlq.arn
    maxReceiveCount     = 3
  })
}

resource "aws_sqs_queue_policy" "hot_path" {
  queue_url = aws_sqs_queue.hot_path.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Sid       = "AllowSNSToSendMessage"
      Effect    = "Allow"
      Principal = { Service = "sns.amazonaws.com" }
      Action    = "sqs:SendMessage"
      Resource  = aws_sqs_queue.hot_path.arn
      Condition = {
        ArnEquals = { "aws:SourceArn" = aws_sns_topic.temperature.arn }
      }
    }]
  })
}

resource "aws_sns_topic_subscription" "temperature_to_hot_path" {
  topic_arn            = aws_sns_topic.temperature.arn
  protocol             = "sqs"
  endpoint             = aws_sqs_queue.hot_path.arn
  raw_message_delivery = true

  depends_on = [aws_sqs_queue_policy.hot_path]
}
