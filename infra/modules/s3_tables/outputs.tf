output "table_bucket_arn" {
  description = "ARN of the S3 Table Bucket"
  value       = aws_s3tables_table_bucket.lakehouse.arn
}

output "table_bucket_name" {
  description = "Name of the S3 Table Bucket"
  value       = aws_s3tables_table_bucket.lakehouse.name
}

output "namespace" {
  description = "Namespace (database) of the raw Iceberg layer"
  value       = aws_s3tables_namespace.raw.namespace
}

output "athena_catalog" {
  description = "Catalog name to use in Athena: \"s3tablescatalog/<table-bucket>\""
  value       = "s3tablescatalog/${aws_s3tables_table_bucket.lakehouse.name}"
}

output "table_name" {
  description = "Name of the raw Iceberg table"
  value       = aws_s3tables_table.sensor_readings.name
}

output "table_arn" {
  description = "ARN of the raw Iceberg table"
  value       = aws_s3tables_table.sensor_readings.arn
}
