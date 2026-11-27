provider "aws" {
  region  = var.region
  profile = var.aws_profile

  default_tags {
    tags = {
      Project     = "uptime-monitor"
      Environment = var.environment
      ManagedBy   = "terraform"
      Stack       = "core"
    }
  }
}

locals {
  # Mọi tài nguyên IAM phải bắt đầu bằng "uptime-" để khớp uptime-deployer-policy.
  name = "uptime-${var.environment}"
}
