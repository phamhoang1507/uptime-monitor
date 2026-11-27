output "state_bucket" {
  description = "Tên S3 bucket giữ Terraform state của stack chính."
  value       = aws_s3_bucket.state.id
}

output "backend_snippet" {
  description = "Dán vào block terraform {} của stack chính."
  value       = <<-EOT
    backend "s3" {
      bucket       = "${aws_s3_bucket.state.id}"
      key          = "uptime-monitor/dev/terraform.tfstate"
      region       = "${var.region}"
      profile      = "${var.aws_profile}"
      encrypt      = true
      use_lockfile = true
    }
  EOT
}
