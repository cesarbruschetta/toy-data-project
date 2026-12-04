variable "aws_region" {
  description = "AWS region to deploy resources"
  type        = string
  default     = "us-east-1"
}

variable "project_name" {
  description = "Project name — used as prefix for all AWS resource names"
  type        = string
  default     = "toy-data-project"
}

# ─── Ingestão ─────────────────────────────────────────────────────────────────

variable "hamm_schedule_expression" {
  description = <<-EOT
    EventBridge schedule for the Hamm drain job.
    Use cron (não rate) para alinhar com o job Glue, que roda ~30 min depois.
  EOT
  type        = string
  default     = "cron(0 */6 * * ? *)"
}

variable "hamm_reserved_concurrency" {
  description = "Reserved concurrency for Hamm (-1 = unreserved, 1 = single execution; needs account concurrency limit > 10)"
  type        = number
  default     = -1
}

variable "landing_retention_days" {
  description = "Days to keep landing JSON Lines files after they arrive (0 = keep forever)"
  type        = number
  default     = 0
}

variable "custom_domain" {
  description = <<-EOT
    Custom domain for the Andy API.
    Leave empty to use only the default API Gateway URL.
    When set, an ACM certificate is created and two DNS records must be
    configured manually in the OVH panel after the first terraform apply.
  EOT
  type        = string
  default     = "andy-api.aws.our-cluster.ovh"
}

variable "hot_ttl_hours" {
  description = "Hours a reading stays in the DynamoDB hot table (hot path) before TTL expiry"
  type        = number
  default     = 48
}

# ─── Lakehouse (Iceberg / S3 Tables) ──────────────────────────────────────────

variable "iceberg_namespace" {
  description = "S3 Tables namespace of the raw Iceberg layer (queried by Athena)"
  type        = string
  default     = "toy_data_raw"
}

variable "iceberg_table_name" {
  description = "Name of the raw Iceberg table written by the Slinky Glue job"
  type        = string
  default     = "sensor_readings"
}

variable "enable_s3tables_catalog_integration" {
  description = <<-EOT
    Create the account-wide `s3tablescatalog` federated catalog (S3 Tables ↔ Glue Data Catalog, IAM mode).
    Set false if the integration was already enabled in this account/region outside this project.
  EOT
  type        = bool
  default     = true
}

variable "glue_job_schedule_expression" {
  description = "Schedule for the Slinky Glue job — 30 min after each Hamm run by default"
  type        = string
  default     = "cron(30 */6 * * ? *)"
}

variable "glue_job_execution_class" {
  description = "Glue execution class: FLEX (cheaper, may start later) or STANDARD"
  type        = string
  default     = "FLEX"
}

# ─── Monitoramento ────────────────────────────────────────────────────────────

variable "alert_email" {
  description = "E-mail to receive pipeline alerts (empty = topic only, no subscription)"
  type        = string
  default     = ""
}

variable "queue_max_age_alarm_seconds" {
  description = "Alarm when the oldest SQS message exceeds this age — should exceed the Hamm interval"
  type        = number
  default     = 25200 # 7h (Hamm roda a cada 6h)
}

# ─── ChatOps (Slack — bot Etch) ───────────────────────────────────────────────
# Defina em infra/slack.auto.tfvars (fora do git). Não são segredos, mas são
# identificadores pessoais do workspace.

variable "slack_team_id" {
  description = "Slack workspace (team) ID allowed to talk to Etch — starts with T"
  type        = string
  default     = ""
}

variable "slack_allowed_user_ids" {
  description = "Slack member IDs allowed to talk to Etch — start with U. Empty = bot ignores everyone"
  type        = list(string)
  default     = []

  validation {
    condition     = alltrue([for id in var.slack_allowed_user_ids : can(regex("^[UW][A-Z0-9]+$", id))])
    error_message = "Member IDs do Slack começam com U (ou W). IDs com D são de conversas, não de usuários."
  }
}
