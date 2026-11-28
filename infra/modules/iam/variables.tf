variable "project_name" {
  type = string
}

variable "data_lake_bucket_arn" {
  description = "ARN of the S3 data lake bucket"
  type        = string
}

variable "sns_topic_arn" {
  description = "ARN of the SNS topic"
  type        = string
}

variable "sqs_queue_arn" {
  description = "ARN of the SQS queue"
  type        = string
}

variable "landing_prefix" {
  description = "Prefix of the landing zone inside the data lake bucket"
  type        = string
  default     = "landing"
}

variable "glue_assets_bucket_arn" {
  description = "ARN of the Glue assets bucket (scripts, temp, Spark UI logs)"
  type        = string
}

variable "table_bucket_arn" {
  description = "ARN of the S3 Table Bucket (Iceberg raw layer)"
  type        = string
}

variable "hot_path_queue_arn" {
  description = "ARN of the hot path SQS queue consumed by Bullseye"
  type        = string
}

variable "hot_table_arn" {
  description = "ARN of the DynamoDB table with recent readings"
  type        = string
}
