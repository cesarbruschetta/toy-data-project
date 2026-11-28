output "sns_topic_arn" {
  value = aws_sns_topic.temperature.arn
}

output "sns_topic_name" {
  value = aws_sns_topic.temperature.name
}

output "sqs_queue_arn" {
  value = aws_sqs_queue.temperature.arn
}

output "sqs_queue_url" {
  value = aws_sqs_queue.temperature.url
}

output "sqs_dlq_arn" {
  value = aws_sqs_queue.temperature_dlq.arn
}

output "sqs_dlq_url" {
  value = aws_sqs_queue.temperature_dlq.url
}

output "sqs_queue_name" {
  value = aws_sqs_queue.temperature.name
}

output "sqs_dlq_name" {
  value = aws_sqs_queue.temperature_dlq.name
}

output "hot_path_queue_arn" {
  value = aws_sqs_queue.hot_path.arn
}

output "hot_path_dlq_name" {
  value = aws_sqs_queue.hot_path_dlq.name
}
