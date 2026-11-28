# ─── S3 Data Lake (landing zone) ─────────────────────────────────────────────
#
# Nota: os nomes dos buckets existentes não levam o account ID. Renomear força a
# recriação do bucket (perda dos dados), então eles foram mantidos. Buckets novos
# usam o sufixo com o account ID para evitar colisão no namespace global do S3.

resource "aws_s3_bucket" "data_lake" {
  bucket = "${var.project_name}-data-lake"
}

resource "aws_s3_bucket_server_side_encryption_configuration" "data_lake" {
  bucket = aws_s3_bucket.data_lake.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_public_access_block" "data_lake" {
  bucket = aws_s3_bucket.data_lake.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_policy" "data_lake" {
  bucket = aws_s3_bucket.data_lake.id
  policy = data.aws_iam_policy_document.tls_only["data_lake"].json

  depends_on = [aws_s3_bucket_public_access_block.data_lake]
}

resource "aws_s3_bucket_lifecycle_configuration" "data_lake" {
  bucket = aws_s3_bucket.data_lake.id

  rule {
    id     = "abort-incomplete-multipart-uploads"
    status = "Enabled"

    filter {}

    abort_incomplete_multipart_upload {
      days_after_initiation = 7
    }
  }

  # Depois da conversão para Iceberg a landing serve só para replay/backfill.
  # landing_retention_days = 0 mantém os arquivos para sempre.
  dynamic "rule" {
    for_each = var.landing_retention_days > 0 ? [1] : []

    content {
      id     = "expire-landing"
      status = "Enabled"

      filter {
        prefix = "landing/"
      }

      expiration {
        days = var.landing_retention_days
      }
    }
  }
}

# ─── S3 Athena Results ────────────────────────────────────────────────────────

resource "aws_s3_bucket" "athena_results" {
  bucket = "${var.project_name}-athena-results"
}

resource "aws_s3_bucket_server_side_encryption_configuration" "athena_results" {
  bucket = aws_s3_bucket.athena_results.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_public_access_block" "athena_results" {
  bucket = aws_s3_bucket.athena_results.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_policy" "athena_results" {
  bucket = aws_s3_bucket.athena_results.id
  policy = data.aws_iam_policy_document.tls_only["athena_results"].json

  depends_on = [aws_s3_bucket_public_access_block.athena_results]
}

resource "aws_s3_bucket_lifecycle_configuration" "athena_results" {
  bucket = aws_s3_bucket.athena_results.id

  rule {
    id     = "expire-query-results"
    status = "Enabled"

    filter {}

    expiration {
      days = 7
    }

    abort_incomplete_multipart_upload {
      days_after_initiation = 1
    }
  }
}

# ─── S3 Glue Assets (scripts, temp, Spark UI logs) ────────────────────────────

resource "aws_s3_bucket" "glue_assets" {
  bucket = "${var.project_name}-glue-assets-${var.aws_account_id}"
}

resource "aws_s3_bucket_server_side_encryption_configuration" "glue_assets" {
  bucket = aws_s3_bucket.glue_assets.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_public_access_block" "glue_assets" {
  bucket = aws_s3_bucket.glue_assets.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_policy" "glue_assets" {
  bucket = aws_s3_bucket.glue_assets.id
  policy = data.aws_iam_policy_document.tls_only["glue_assets"].json

  depends_on = [aws_s3_bucket_public_access_block.glue_assets]
}

resource "aws_s3_bucket_lifecycle_configuration" "glue_assets" {
  bucket = aws_s3_bucket.glue_assets.id

  rule {
    id     = "expire-temp"
    status = "Enabled"

    filter {
      prefix = "temp/"
    }

    expiration {
      days = 7
    }
  }

  rule {
    id     = "expire-spark-ui-logs"
    status = "Enabled"

    filter {
      prefix = "spark-ui-logs/"
    }

    expiration {
      days = 14
    }
  }
}

# ─── Policy comum: nega acesso sem TLS ───────────────────────────────────────

locals {
  bucket_arns = {
    data_lake      = aws_s3_bucket.data_lake.arn
    athena_results = aws_s3_bucket.athena_results.arn
    glue_assets    = aws_s3_bucket.glue_assets.arn
  }
}

data "aws_iam_policy_document" "tls_only" {
  for_each = local.bucket_arns

  statement {
    sid     = "DenyInsecureTransport"
    effect  = "Deny"
    actions = ["s3:*"]

    principals {
      type        = "*"
      identifiers = ["*"]
    }

    resources = [each.value, "${each.value}/*"]

    condition {
      test     = "Bool"
      variable = "aws:SecureTransport"
      values   = ["false"]
    }
  }
}
