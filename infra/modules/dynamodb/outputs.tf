output "table_name" {
  value = aws_dynamodb_table.readings_hot.name
}

output "table_arn" {
  value = aws_dynamodb_table.readings_hot.arn
}
