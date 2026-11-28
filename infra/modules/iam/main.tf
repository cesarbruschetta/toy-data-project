# ─── Andy Lambda Role ────────────────────────────────────────────────────────

resource "aws_iam_role" "andy_lambda" {
  name = "${var.project_name}-andy-lambda-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "lambda.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_role_policy_attachment" "andy_basic_execution" {
  role       = aws_iam_role.andy_lambda.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

resource "aws_iam_role_policy" "andy_sns_publish" {
  name = "andy-sns-publish"
  role = aws_iam_role.andy_lambda.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = "sns:Publish"
      Resource = var.sns_topic_arn
    }]
  })
}

# ─── Hamm Lambda Role ────────────────────────────────────────────────────────

resource "aws_iam_role" "hamm_lambda" {
  name = "${var.project_name}-hamm-lambda-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "lambda.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_role_policy_attachment" "hamm_basic_execution" {
  role       = aws_iam_role.hamm_lambda.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

resource "aws_iam_role_policy" "hamm_sqs_consume" {
  name = "hamm-sqs-consume"
  role = aws_iam_role.hamm_lambda.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Action = [
        "sqs:ReceiveMessage",
        "sqs:DeleteMessage",
        "sqs:DeleteMessageBatch",
        "sqs:GetQueueAttributes",
        "sqs:GetQueueUrl"
      ]
      Resource = var.sqs_queue_arn
    }]
  })
}

resource "aws_iam_role_policy" "hamm_s3_write" {
  name = "hamm-s3-data-lake-write"
  role = aws_iam_role.hamm_lambda.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Action = [
        "s3:PutObject",
        "s3:ListBucket"
      ]
      Resource = [
        var.data_lake_bucket_arn,
        "${var.data_lake_bucket_arn}/*"
      ]
    }]
  })
}

# ─── Bullseye Lambda Role (hot path: SQS → DynamoDB) ─────────────────────────

resource "aws_iam_role" "bullseye_lambda" {
  name = "${var.project_name}-bullseye-lambda-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "lambda.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_role_policy_attachment" "bullseye_basic_execution" {
  role       = aws_iam_role.bullseye_lambda.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

resource "aws_iam_role_policy" "bullseye_hot_path" {
  name = "bullseye-hot-path"
  role = aws_iam_role.bullseye_lambda.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid      = "ConsumeHotPathQueue"
        Effect   = "Allow"
        Action   = ["sqs:ReceiveMessage", "sqs:DeleteMessage", "sqs:GetQueueAttributes"]
        Resource = var.hot_path_queue_arn
      },
      {
        Sid      = "WriteHotTable"
        Effect   = "Allow"
        Action   = ["dynamodb:PutItem", "dynamodb:BatchWriteItem"]
        Resource = var.hot_table_arn
      }
    ]
  })
}

# ─── Glue Job Role (Slinky: landing JSON → Iceberg / S3 Tables) ─────────────────

resource "aws_iam_role" "glue_job" {
  name = "${var.project_name}-glue-job-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "glue.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

# Baseline do Glue: logs, métricas, catálogo (glue:*), bookmarks
resource "aws_iam_role_policy_attachment" "glue_service" {
  role       = aws_iam_role.glue_job.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSGlueServiceRole"
}

resource "aws_iam_role_policy" "glue_job_data" {
  name = "glue-job-data-access"
  role = aws_iam_role.glue_job.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid      = "LandingRead"
        Effect   = "Allow"
        Action   = ["s3:GetObject"]
        Resource = "${var.data_lake_bucket_arn}/${var.landing_prefix}/*"
      },
      {
        Sid      = "LandingList"
        Effect   = "Allow"
        Action   = ["s3:ListBucket"]
        Resource = var.data_lake_bucket_arn
        Condition = {
          StringLike = { "s3:prefix" = ["${var.landing_prefix}/*", "${var.landing_prefix}"] }
        }
      },
      {
        Sid    = "GlueAssets"
        Effect = "Allow"
        Action = ["s3:GetObject", "s3:PutObject", "s3:DeleteObject", "s3:ListBucket"]
        Resource = [
          var.glue_assets_bucket_arn,
          "${var.glue_assets_bucket_arn}/*"
        ]
      },
      {
        # Acesso aos dados das tabelas Iceberg no table bucket (modo IAM)
        Sid    = "S3TablesReadWrite"
        Effect = "Allow"
        Action = [
          "s3tables:GetTableBucket",
          "s3tables:GetNamespace",
          "s3tables:ListNamespaces",
          "s3tables:ListTables",
          "s3tables:GetTable",
          "s3tables:CreateTable",
          "s3tables:GetTableMetadataLocation",
          "s3tables:UpdateTableMetadataLocation",
          "s3tables:GetTableData",
          "s3tables:PutTableData"
        ]
        Resource = [
          var.table_bucket_arn,
          "${var.table_bucket_arn}/table/*"
        ]
      }
    ]
  })
}
