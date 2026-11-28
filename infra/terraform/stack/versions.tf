terraform {
  required_version = ">= 1.10.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }

    archive = {
      source  = "hashicorp/archive"
      version = "~> 2.4"
    }
  }

  # bucket và key được truyền lúc init (xem README bên dưới) để tách state dev/prod:
  #   terraform init \
  #     -backend-config="bucket=<state bucket>" \
  #     -backend-config="key=uptime-monitor/<env>/terraform.tfstate"
  # Credentials lấy từ AWS_PROFILE (local) hoặc OIDC role (CI).
  backend "s3" {
    region       = "ap-southeast-1"
    encrypt      = true
    use_lockfile = true
  }
}
