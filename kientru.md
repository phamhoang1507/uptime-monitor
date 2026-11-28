Lõi serverless: EventBridge (mỗi phút) → Lambda checker → DynamoDB (state, TTL) → SQS (kèm DLQ) → Lambda notifier → SNS email + Telegram.
API + Nginx + Docker Compose: chạy trên 1 EC2 t3.micro, đọc/ghi DynamoDB qua instance role.
Status page: S3.
Redis bỏ trên AWS. Dedup chuyển sang DynamoDB conditional write + TTL, vì Lambda trong VPC muốn ra internet cần NAT (nằm trong danh sách cấm).