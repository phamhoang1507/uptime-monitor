# Cả hai Lambda dùng chung một package (chỉ stdlib + boto3 có sẵn trong runtime,
# nên không cần bước build/đóng gói dependency).
data "archive_file" "lambda" {
  type        = "zip"
  source_dir  = "${path.module}/../../../lambdas/src"
  output_path = "${path.module}/build/lambda.zip"
}

# Tạo log group tường minh để đặt retention (mặc định Lambda giữ log vĩnh viễn).
resource "aws_cloudwatch_log_group" "checker" {
  name              = "/aws/lambda/${local.name}-checker"
  retention_in_days = 7
}

resource "aws_cloudwatch_log_group" "notifier" {
  name              = "/aws/lambda/${local.name}-notifier"
  retention_in_days = 7
}

# Lambda chạy NGOÀI VPC: ra internet trực tiếp để probe, không cần NAT Gateway.
resource "aws_lambda_function" "checker" {
  function_name    = "${local.name}-checker"
  role             = aws_iam_role.checker.arn
  runtime          = "python3.12"
  handler          = "checker.handler"
  filename         = data.archive_file.lambda.output_path
  source_code_hash = data.archive_file.lambda.output_base64sha256
  timeout          = 50
  memory_size      = 128

  environment {
    variables = {
      TABLE_NAME        = aws_dynamodb_table.data.name
      ALERT_QUEUE_URL   = aws_sqs_queue.alerts.url
      FAILURE_THRESHOLD = tostring(var.failure_threshold)
      HISTORY_TTL_DAYS  = "7"
      LOG_LEVEL         = "INFO"
    }
  }

  depends_on = [
    aws_cloudwatch_log_group.checker,
    aws_iam_role_policy.checker,
  ]
}

resource "aws_lambda_function" "notifier" {
  function_name    = "${local.name}-notifier"
  role             = aws_iam_role.notifier.arn
  runtime          = "python3.12"
  handler          = "notifier.handler"
  filename         = data.archive_file.lambda.output_path
  source_code_hash = data.archive_file.lambda.output_base64sha256
  timeout          = 30
  memory_size      = 128

  environment {
    variables = {
      SNS_TOPIC_ARN      = aws_sns_topic.alerts.arn
      TELEGRAM_BOT_TOKEN = var.telegram_bot_token
      TELEGRAM_CHAT_ID   = var.telegram_chat_id
      LOG_LEVEL          = "INFO"
    }
  }

  depends_on = [
    aws_cloudwatch_log_group.notifier,
    aws_iam_role_policy.notifier,
  ]
}

# SQS -> notifier. ReportBatchItemFailures: chỉ message lỗi mới được retry
# (tối đa 3 lần rồi vào DLQ theo redrive_policy của queue).
resource "aws_lambda_event_source_mapping" "notifier" {
  event_source_arn        = aws_sqs_queue.alerts.arn
  function_name           = aws_lambda_function.notifier.arn
  batch_size              = 10
  function_response_types = ["ReportBatchItemFailures"]

  scaling_config {
    maximum_concurrency = 2
  }

  depends_on = [aws_iam_role_policy.notifier]
}

# EventBridge Scheduler: AWS ghi rõ miễn phí 14.000.000 lượt/tháng; 1 lượt/phút ~ 43.200 lượt/tháng.
# Chỉ hỗ trợ độ phân giải 1 phút nên monitor interval < 60s thực tế chạy mỗi phút.
resource "aws_scheduler_schedule" "checker" {
  name                = "${local.name}-checker-every-minute"
  group_name          = "default"
  schedule_expression = "rate(1 minute)"
  state               = var.schedule_enabled ? "ENABLED" : "DISABLED"

  flexible_time_window {
    mode = "OFF"
  }

  target {
    arn      = aws_lambda_function.checker.arn
    role_arn = aws_iam_role.scheduler.arn

    retry_policy {
      maximum_retry_attempts       = 0
      maximum_event_age_in_seconds = 60
    }
  }

  depends_on = [aws_iam_role_policy.scheduler]
}
