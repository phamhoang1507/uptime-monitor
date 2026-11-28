1. tạo thông báo vượt quá hạn mức sử dụng trong aws 

Billing and Cost Management → Billing preferences → Alert preferences → Edit. Tick Receive AWS Free Tier alerts (nhập email) và Receive CloudWatch Billing Alerts,

Budgets → Create budget → Use a template (simplified) → Monthly cost budget

2. Cài awl cli và teraform 

winget install -e --id Amazon.AWSCLI
winget install -e --id Hashicorp.Terraform

3. tạo iam user cho teraform dự án này 

tạo police trước xong sau đó tạo user áp dụng police vừa tạo xong tải accesskey về 

4. tao cac service cho s3 sau do chay 

terraform init
terraform plan -out=tfplan
terraform apply tfplan
terraform output

5. tao cac service stack su dung sau do chay 
export AWS_PROFILE=uptime
export TF_VAR_alert_email="pdhoang157@gmail.com"
cd vao thu muc do

B=$(terraform -chdir=../bootstrap output -raw state_bucket)
terraform init \
  -backend-config="bucket=$B" \
  -backend-config="key=uptime-monitor/dev/terraform.tfstate"

terraform plan -var-file=envs/dev.tfvars -out=tfplan
terraform apply tfplan

6. tao lamdas src,test va scripts de chay

terraform init
terraform plan -var-file=envs/dev.tfvars -out=tfplan
terraform apply tfplan
cd ../../..
chmod +x scripts/seed-monitor.sh
scripts/seed-monitor.sh https://example.com/ 60 10
scripts/seed-monitor.sh https://khong-ton-tai.invalid/ 60 10

xem log aws logs tail /aws/lambda/uptime-dev-checker --since 5m

7. Sua API them cac file can thiet xong chay lenh 

cp .env.example .env
sed -i "s|^TABLE_NAME=.*|TABLE_NAME=$(terraform -chdir=infra/terraform/stack output -raw dynamodb_table_name)|" .env

eval "$(aws configure export-credentials --profile uptime --format env)"
docker compose up -d --build --remove-orphans

test

curl -s localhost:8000/ready
curl -s localhost:8000/monitors
curl -s localhost:8000/status
curl -s -X POST localhost:8000/monitors -H "Content-Type: application/json" \
  -d '{"url":"https://github.com","interval_seconds":60,"timeout_seconds":10}'
sleep 90; curl -s localhost:8000/status

8. 