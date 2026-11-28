variable "project_name" {
  type = string
}

variable "aws_account_id" {
  type = string
}

variable "glue_role_arn" {
  description = "IAM role assumed by the Glue job"
  type        = string
}

variable "glue_assets_bucket_name" {
  description = "Bucket for the job script, temp files and Spark UI logs"
  type        = string
}

variable "script_path" {
  description = "Local path to the job script (jobs/slinky/job.py)"
  type        = string
}

variable "landing_path" {
  description = "S3 path of the landing JSON Lines files (e.g. s3://bucket/landing/topic/)"
  type        = string
}

variable "table_bucket_name" {
  description = "S3 Table Bucket name"
  type        = string
}

variable "namespace" {
  description = "S3 Tables namespace"
  type        = string
}

variable "table_name" {
  description = "Iceberg table name"
  type        = string
}

variable "schedule_expression" {
  description = "Glue trigger cron, e.g. cron(30 */6 * * ? *)"
  type        = string
}

variable "schedule_enabled" {
  description = "Whether the scheduled trigger is active"
  type        = bool
  default     = true
}

variable "execution_class" {
  description = "STANDARD or FLEX"
  type        = string
  default     = "FLEX"

  validation {
    condition     = contains(["STANDARD", "FLEX"], var.execution_class)
    error_message = "execution_class must be STANDARD or FLEX."
  }
}

variable "number_of_workers" {
  description = "Number of G.1X workers (minimum 2)"
  type        = number
  default     = 2
}

variable "timeout_minutes" {
  description = "Job timeout in minutes"
  type        = number
  default     = 30
}

variable "log_retention_days" {
  description = "Retention of the job CloudWatch log groups"
  type        = number
  default     = 14
}
