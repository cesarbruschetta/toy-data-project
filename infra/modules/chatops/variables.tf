variable "project_name" {
  type = string
}

variable "aws_account_id" {
  type = string
}

variable "aws_region" {
  type = string
}

variable "lambdas_source_dir" {
  description = "Path to the lambdas source directory (the Etch code lives in <dir>/etch)"
  type        = string
}

variable "hot_table_name" {
  description = "DynamoDB hot path table read by the worker"
  type        = string
}

variable "hot_table_arn" {
  description = "ARN of the DynamoDB hot path table"
  type        = string
}

variable "slack_team_id" {
  description = "Slack workspace (team) ID allowed to talk to Etch — starts with T"
  type        = string
}

variable "slack_allowed_user_ids" {
  description = "Slack member IDs allowed to talk to Etch — start with U. Empty = nobody (bot stays closed)"
  type        = list(string)
}

variable "display_timezone" {
  description = "Timezone used in charts and messages"
  type        = string
  default     = "America/Sao_Paulo"
}
