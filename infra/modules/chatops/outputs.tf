output "request_url" {
  description = "Slack Event Subscriptions Request URL (Lambda Function URL of the receiver)"
  value       = aws_lambda_function_url.receiver.function_url
}

output "receiver_function_name" {
  value = aws_lambda_function.receiver.function_name
}

output "worker_function_name" {
  value = aws_lambda_function.worker.function_name
}

output "signing_secret_param" {
  description = "SSM parameter (SecureString) holding the Slack signing secret"
  value       = local.signing_secret_param
}

output "bot_token_param" {
  description = "SSM parameter (SecureString) holding the Slack bot token"
  value       = local.bot_token_param
}
