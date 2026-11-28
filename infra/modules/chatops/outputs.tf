output "whatsapp_inbound_topic_arn" {
  description = "SNS topic to select as the WABA message and event destination"
  value       = aws_sns_topic.whatsapp_inbound.arn
}
