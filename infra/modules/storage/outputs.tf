output "data_lake_bucket_name" {
  value = aws_s3_bucket.data_lake.bucket
}

output "data_lake_bucket_arn" {
  value = aws_s3_bucket.data_lake.arn
}

output "athena_results_bucket_name" {
  value = aws_s3_bucket.athena_results.bucket
}

output "athena_results_bucket_arn" {
  value = aws_s3_bucket.athena_results.arn
}

output "glue_assets_bucket_name" {
  value = aws_s3_bucket.glue_assets.bucket
}

output "glue_assets_bucket_arn" {
  value = aws_s3_bucket.glue_assets.arn
}
