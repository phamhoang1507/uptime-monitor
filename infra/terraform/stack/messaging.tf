resource "aws_sqs_queue" "alerts_dlq" {
  name                      = "${local.name}-alerts-dlq"
  message_retention_seconds = 1209600 # 14 ngày
  sqs_managed_sse_enabled   = true
}

resource "aws_sqs_queue" "alerts" {
  name                       = "${local.name}-alerts"
  visibility_timeout_seconds = 60
  message_retention_seconds  = 345600 # 4 ngày
  receive_wait_time_seconds  = 20     # long polling, giảm request rỗng
  sqs_managed_sse_enabled    = true

  redrive_policy = jsonencode({
    deadLetterTargetArn = aws_sqs_queue.alerts_dlq.arn
    maxReceiveCount     = 3
  })
}

# Không bật SSE bằng KMS: AWS-managed key tính phí theo request, nội dung alert không nhạy cảm.
resource "aws_sns_topic" "alerts" {
  name = "${local.name}-alerts"
}

# Subscription ở trạng thái PendingConfirmation cho tới khi bạn bấm link trong email.
resource "aws_sns_topic_subscription" "email" {
  topic_arn = aws_sns_topic.alerts.arn
  protocol  = "email"
  endpoint  = var.alert_email
}
