variable "project_name" {
  type = string
}

variable "andy_role_arn" {
  description = "IAM role ARN for the Andy Lambda"
  type        = string
}

variable "hamm_role_arn" {
  description = "IAM role ARN for the Hamm Lambda"
  type        = string
}

variable "sns_topic_arn" {
  description = "ARN of the SNS topic to publish to"
  type        = string
}

variable "sqs_queue_url" {
  description = "URL of the SQS queue — used by Hamm to poll messages via SDK"
  type        = string
}

variable "lambdas_source_dir" {
  description = "Path to the lambdas source directory"
  type        = string
}

variable "hamm_schedule_expression" {
  description = "EventBridge schedule expression for the Hamm drain job"
  type        = string
}

variable "hamm_max_messages_per_run" {
  description = "Upper bound of messages drained by one Hamm execution"
  type        = number
  default     = 5000
}

variable "hamm_reserved_concurrency" {
  description = "Reserved concurrency for Hamm (-1 = unreserved, 1 = single execution)"
  type        = number
  default     = -1
}

variable "landing_prefix" {
  description = "Prefix of the landing zone inside the data lake bucket"
  type        = string
  default     = "landing"
}

variable "topic_prefix" {
  description = "Dataset folder under the landing prefix"
  type        = string
  default     = "toydata-topic-temperature-v1"
}

# ─── S3 Data Lake ─────────────────────────────────────────────────────────────

variable "data_lake_bucket_name" {
  description = "Name of the S3 data lake bucket (landing zone)"
  type        = string
}

# ─── Hot path (Bullseye) ──────────────────────────────────────────────────────

variable "bullseye_role_arn" {
  description = "IAM role ARN for the Bullseye Lambda"
  type        = string
}

variable "hot_path_queue_arn" {
  description = "ARN of the hot path SQS queue (event source of Bullseye)"
  type        = string
}

variable "hot_table_name" {
  description = "DynamoDB table with recent readings"
  type        = string
}

variable "hot_ttl_hours" {
  description = "How long readings stay in the hot table"
  type        = number
  default     = 48
}
