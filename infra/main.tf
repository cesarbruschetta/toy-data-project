terraform {
  required_version = "~> 1.14.9"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.48.0"
    }
    archive = {
      source  = "hashicorp/archive"
      version = "~> 2.8.0"
    }
  }

  backend "s3" {
    bucket       = "dev-643626749185-project-tfstate"
    key          = "terraform/toy-data-project.tfstate"
    region       = "us-east-1"
    encrypt      = true
    use_lockfile = true
  }
}

provider "aws" {
  region = var.aws_region

  default_tags {
    tags = {
      Project   = var.project_name
      ManagedBy = "terraform"
    }
  }
}

locals {
  account_id     = data.aws_caller_identity.current.account_id
  landing_prefix = "landing"
  topic_prefix   = "toydata-topic-temperature-v1"
}

# ─── Módulos ──────────────────────────────────────────────────────────────────

module "storage" {
  source = "./modules/storage"

  project_name           = var.project_name
  aws_account_id         = local.account_id
  landing_retention_days = var.landing_retention_days
}

module "messaging" {
  source = "./modules/messaging"

  project_name = var.project_name
}

module "dynamodb" {
  source = "./modules/dynamodb"

  project_name = var.project_name
}

module "s3_tables" {
  source = "./modules/s3_tables"

  project_name               = var.project_name
  aws_account_id             = local.account_id
  aws_region                 = var.aws_region
  namespace                  = var.iceberg_namespace
  table_name                 = var.iceberg_table_name
  enable_catalog_integration = var.enable_s3tables_catalog_integration
}

module "iam" {
  source = "./modules/iam"

  project_name           = var.project_name
  data_lake_bucket_arn   = module.storage.data_lake_bucket_arn
  glue_assets_bucket_arn = module.storage.glue_assets_bucket_arn
  table_bucket_arn       = module.s3_tables.table_bucket_arn
  sns_topic_arn          = module.messaging.sns_topic_arn
  sqs_queue_arn          = module.messaging.sqs_queue_arn
  hot_path_queue_arn     = module.messaging.hot_path_queue_arn
  hot_table_arn          = module.dynamodb.table_arn
  landing_prefix         = local.landing_prefix
}

module "lambda" {
  source = "./modules/lambda"

  project_name              = var.project_name
  andy_role_arn             = module.iam.andy_lambda_role_arn
  hamm_role_arn             = module.iam.hamm_lambda_role_arn
  sns_topic_arn             = module.messaging.sns_topic_arn
  sqs_queue_url             = module.messaging.sqs_queue_url
  lambdas_source_dir        = "${path.module}/../lambdas"
  hamm_schedule_expression  = var.hamm_schedule_expression
  hamm_reserved_concurrency = var.hamm_reserved_concurrency
  data_lake_bucket_name     = module.storage.data_lake_bucket_name
  landing_prefix            = local.landing_prefix
  topic_prefix              = local.topic_prefix

  bullseye_role_arn  = module.iam.bullseye_lambda_role_arn
  hot_path_queue_arn = module.messaging.hot_path_queue_arn
  hot_table_name     = module.dynamodb.table_name
  hot_ttl_hours      = var.hot_ttl_hours
}

module "api_gateway" {
  source = "./modules/api_gateway"

  project_name           = var.project_name
  aws_account_id         = local.account_id
  andy_lambda_arn        = module.lambda.andy_lambda_arn
  andy_lambda_invoke_arn = module.lambda.andy_lambda_invoke_arn
  custom_domain          = var.custom_domain
}

module "etl" {
  source = "./modules/etl"

  project_name            = var.project_name
  aws_account_id          = local.account_id
  glue_role_arn           = module.iam.glue_job_role_arn
  glue_assets_bucket_name = module.storage.glue_assets_bucket_name
  script_path             = "${path.module}/../jobs/slinky/job.py"
  landing_path            = "s3://${module.storage.data_lake_bucket_name}/${local.landing_prefix}/${local.topic_prefix}/"
  table_bucket_name       = module.s3_tables.table_bucket_name
  namespace               = module.s3_tables.namespace
  table_name              = module.s3_tables.table_name
  schedule_expression     = var.glue_job_schedule_expression
  execution_class         = var.glue_job_execution_class

  # O job depende do catálogo federado s3tablescatalog para enxergar o table bucket
  depends_on = [module.s3_tables]
}

module "athena" {
  source = "./modules/athena"

  project_name          = var.project_name
  athena_results_bucket = module.storage.athena_results_bucket_name
  iceberg_catalog       = module.s3_tables.athena_catalog
  iceberg_namespace     = module.s3_tables.namespace
  iceberg_table         = var.iceberg_table_name
}

module "monitoring" {
  source = "./modules/monitoring"

  project_name          = var.project_name
  aws_account_id        = local.account_id
  alert_email           = var.alert_email
  sqs_queue_name        = module.messaging.sqs_queue_name
  sqs_dlq_name          = module.messaging.sqs_dlq_name
  queue_max_age_seconds = var.queue_max_age_alarm_seconds
  lambda_function_names = [
    module.lambda.andy_lambda_name,
    module.lambda.hamm_lambda_name,
    module.lambda.bullseye_lambda_name,
    module.chatops.receiver_function_name,
    module.chatops.worker_function_name,
  ]
  hot_path_dlq_name = module.messaging.hot_path_dlq_name
  glue_job_name     = module.etl.job_name
}

module "chatops" {
  source = "./modules/chatops"

  project_name           = var.project_name
  aws_account_id         = local.account_id
  aws_region             = var.aws_region
  lambdas_source_dir     = "${path.module}/../lambdas"
  hot_table_name         = module.dynamodb.table_name
  hot_table_arn          = module.dynamodb.table_arn
  slack_team_id          = var.slack_team_id
  slack_allowed_user_ids = var.slack_allowed_user_ids
}

# ─── Data sources ─────────────────────────────────────────────────────────────

data "aws_caller_identity" "current" {}
