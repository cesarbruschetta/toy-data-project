output "api_gateway_url" {
  description = "Base URL of the API Gateway (default AWS domain)"
  value       = module.api_gateway.api_url
}

output "api_temperature_endpoint" {
  description = "Full URL for POST /temperature (default AWS domain)"
  value       = "${module.api_gateway.api_url}/temperature"
}

output "custom_domain_url" {
  description = "Custom domain URL — empty if custom_domain was not configured"
  value       = module.api_gateway.custom_domain_url
}

output "custom_domain_target" {
  description = "CNAME target to configure in OVH DNS for the custom domain"
  value       = module.api_gateway.custom_domain_target
}

output "acm_validation_cname" {
  description = "CNAME record to create in OVH to validate the ACM certificate"
  value       = module.api_gateway.acm_validation_cname
}

output "sns_topic_arn" {
  description = "ARN of the SNS topic"
  value       = module.messaging.sns_topic_arn
}

output "sqs_queue_url" {
  description = "URL of the SQS queue"
  value       = module.messaging.sqs_queue_url
}

output "sqs_dlq_url" {
  description = "URL of the SQS Dead Letter Queue"
  value       = module.messaging.sqs_dlq_url
}

output "data_lake_bucket_name" {
  description = "Name of the S3 data lake bucket (landing zone, JSON Lines)"
  value       = module.storage.data_lake_bucket_name
}

output "athena_results_bucket" {
  description = "Name of the S3 bucket for Athena query results"
  value       = module.storage.athena_results_bucket_name
}

output "athena_workgroup" {
  description = "Name of the Athena workgroup"
  value       = module.athena.workgroup_name
}

output "andy_lambda_name" {
  description = "Name of the Andy producer Lambda"
  value       = module.lambda.andy_lambda_name
}

output "hamm_lambda_name" {
  description = "Name of the Hamm consumer Lambda"
  value       = module.lambda.hamm_lambda_name
}

output "hamm_schedule" {
  description = "EventBridge schedule for the Hamm drain job"
  value       = var.hamm_schedule_expression
}

# ─── Lakehouse ────────────────────────────────────────────────────────────────

output "table_bucket_name" {
  description = "S3 Table Bucket holding the Iceberg tables (raw layer)"
  value       = module.s3_tables.table_bucket_name
}

output "iceberg_table" {
  description = "Fully qualified Iceberg table for Athena queries"
  value       = "\"${module.s3_tables.athena_catalog}\".\"${module.s3_tables.namespace}\".\"${var.iceberg_table_name}\""
}

output "glue_job_name" {
  description = "Name of the Slinky Glue job (landing JSON → Iceberg raw)"
  value       = module.etl.job_name
}

output "glue_assets_bucket" {
  description = "Bucket with Glue scripts, temp files and Spark UI logs"
  value       = module.storage.glue_assets_bucket_name
}

output "alerts_topic_arn" {
  description = "SNS topic receiving pipeline alerts"
  value       = module.monitoring.alerts_topic_arn
}

# ─── Hot path ─────────────────────────────────────────────────────────────────

output "hot_table_name" {
  description = "DynamoDB table with recent readings (hot path, TTL)"
  value       = module.dynamodb.table_name
}

output "bullseye_lambda_name" {
  description = "Name of the Bullseye hot path Lambda"
  value       = module.lambda.bullseye_lambda_name
}

# ─── ChatOps ──────────────────────────────────────────────────────────────────

output "etch_request_url" {
  description = "Request URL for the Slack app Event Subscriptions (Etch receiver Function URL)"
  value       = module.chatops.request_url
}

output "etch_signing_secret_param" {
  description = "SSM SecureString to store the Slack signing secret (created outside Terraform)"
  value       = module.chatops.signing_secret_param
}

output "etch_bot_token_param" {
  description = "SSM SecureString to store the Slack bot token (created outside Terraform)"
  value       = module.chatops.bot_token_param
}
