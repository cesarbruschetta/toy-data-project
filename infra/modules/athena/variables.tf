variable "project_name" {
  type = string
}

variable "athena_results_bucket" {
  description = "Name of the S3 bucket for Athena query results"
  type        = string
}

variable "iceberg_catalog" {
  description = "Athena catalog of the S3 Tables bucket, e.g. s3tablescatalog/<table-bucket>"
  type        = string
}

variable "iceberg_namespace" {
  description = "S3 Tables namespace of the raw Iceberg table"
  type        = string
}

variable "iceberg_table" {
  description = "Name of the raw Iceberg table"
  type        = string
}
