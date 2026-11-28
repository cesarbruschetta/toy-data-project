output "andy_lambda_role_arn" {
  value = aws_iam_role.andy_lambda.arn
}

output "hamm_lambda_role_arn" {
  value = aws_iam_role.hamm_lambda.arn
}

output "glue_job_role_arn" {
  value = aws_iam_role.glue_job.arn
}

output "bullseye_lambda_role_arn" {
  value = aws_iam_role.bullseye_lambda.arn
}
