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

output "checker_function_name" {
  value = aws_lambda_function.checker.function_name
}

output "notifier_function_name" {
  value = aws_lambda_function.notifier.function_name
}

output "checker_log_group" {
  value = aws_cloudwatch_log_group.checker.name
}

output "notifier_log_group" {
  value = aws_cloudwatch_log_group.notifier.name
}

output "schedule_name" {
  value = aws_scheduler_schedule.checker.name
}
