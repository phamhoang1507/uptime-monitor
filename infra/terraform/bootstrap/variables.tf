variable "region" {
  description = "AWS region cho state bucket (phải trùng region của stack chính)."
  type        = string
  default     = "ap-southeast-1"
}

variable "aws_profile" {
  description = "AWS CLI profile dùng để chạy Terraform."
  type        = string
  default     = "uptime"
}
