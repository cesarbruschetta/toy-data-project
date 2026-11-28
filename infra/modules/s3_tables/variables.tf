variable "project_name" {
  description = "Project name — used as prefix for resource names"
  type        = string
}

variable "aws_account_id" {
  description = "AWS account ID"
  type        = string
}

variable "aws_region" {
  description = "AWS region of the table bucket"
  type        = string
}

variable "namespace" {
  description = "S3 Tables namespace of the raw Iceberg layer (letters, numbers and underscores)"
  type        = string
}

variable "table_name" {
  description = "Name of the raw Iceberg table"
  type        = string
}

variable "enable_catalog_integration" {
  description = "Create the account-wide s3tablescatalog federated catalog in Glue (set false if already enabled elsewhere)"
  type        = bool
  default     = true
}
