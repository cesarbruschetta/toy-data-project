variable "project_name" {
  type = string
}

variable "aws_account_id" {
  description = "AWS account ID — used to ensure globally unique bucket names"
  type        = string
}

variable "landing_retention_days" {
  description = "Days to keep landing JSON Lines files under landing/ (0 = keep forever)"
  type        = number
  default     = 0
}
