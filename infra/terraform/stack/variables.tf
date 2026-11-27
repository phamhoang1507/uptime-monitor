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

variable "aws_profile" {
  description = "AWS CLI profile. Để null thì dùng AWS_PROFILE hoặc credentials của môi trường (CI)."
  type        = string
  default     = null
}
