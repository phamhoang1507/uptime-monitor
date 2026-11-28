variable "region" {
  description = "AWS region."
  type        = string
  default     = "ap-southeast-1"
}

variable "environment" {
  description = "Tên môi trường, dùng trong tên tài nguyên và state key."
  type        = string

  validation {
    condition     = contains(["dev", "prod"], var.environment)
    error_message = "environment phải là dev hoặc prod."
  }
}

variable "alert_email" {
  description = "Email nhận cảnh báo UP/DOWN (truyền qua TF_VAR_alert_email, không commit)."
  type        = string

  validation {
    condition     = can(regex("^[^@\\s]+@[^@\\s]+\\.[^@\\s]+$", var.alert_email))
    error_message = "alert_email không hợp lệ."
  }
}

variable "failure_threshold" {
  description = "Số lần check fail liên tiếp trước khi chuyển DOWN (chống báo nhầm)."
  type        = number
  default     = 2

  validation {
    condition     = var.failure_threshold >= 1 && var.failure_threshold <= 10
    error_message = "failure_threshold phải từ 1 đến 10."
  }
}

variable "schedule_enabled" {
  description = "Bật/tắt lịch check mỗi phút. Đặt false để tạm dừng mà không destroy."
  type        = bool
  default     = true
}

variable "telegram_bot_token" {
  description = "Token Telegram bot (TF_VAR_telegram_bot_token). Để trống = tắt Telegram. Lưu ý: giá trị nằm trong Terraform state (bucket S3 đã mã hoá, chặn public)."
  type        = string
  default     = ""
  sensitive   = true
}

variable "telegram_chat_id" {
  description = "Telegram chat id nhận cảnh báo. Để trống = tắt Telegram."
  type        = string
  default     = ""
}

variable "aws_profile" {
  description = "AWS CLI profile. Để null thì dùng AWS_PROFILE hoặc credentials của môi trường (CI)."
  type        = string
  default     = null
}
