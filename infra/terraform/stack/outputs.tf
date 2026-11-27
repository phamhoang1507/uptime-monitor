output "dynamodb_table_name" {
  value = aws_dynamodb_table.data.name
}

output "dynamodb_table_arn" {
  value = aws_dynamodb_table.data.arn
}

output "alerts_queue_url" {
  value = aws_sqs_queue.alerts.url
}

output "alerts_queue_arn" {
  value = aws_sqs_queue.alerts.arn
}

output "alerts_dlq_arn" {
  value = aws_sqs_queue.alerts_dlq.arn
}

output "sns_topic_arn" {
  value = aws_sns_topic.alerts.arn
}
