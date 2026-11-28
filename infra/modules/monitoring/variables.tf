variable "project_name" {
  type = string
}

variable "aws_account_id" {
  type = string
}

variable "alert_email" {
  description = "E-mail subscribed to the alerts topic (empty = no subscription)"
  type        = string
  default     = ""
}

variable "sqs_queue_name" {
  type = string
}

variable "sqs_dlq_name" {
  type = string
}

variable "queue_max_age_seconds" {
  description = "Alarm when the oldest queued message is older than this (should exceed the Hamm interval)"
  type        = number
}

variable "lambda_function_names" {
  type = list(string)
}

variable "glue_job_name" {
  type = string
}

variable "hot_path_dlq_name" {
  type = string
}
