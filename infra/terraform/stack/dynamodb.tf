# Single-table design.
#
#   pk=MON#<id>   sk=META              cấu hình monitor (url, interval, timeout...)
#                                      + gsi1pk=MONITOR, gsi1sk=<created_at>  (sparse index)
#   pk=MON#<id>   sk=STATE             trạng thái hiện tại (status, since, consecutive_failures...)
#   pk=MON#<id>   sk=HIST#<epoch_ms>   1 lần check, expires_at = TTL
#   pk=DEDUP#<id>#<status>#<since>     sk=-   khoá idempotency alert, expires_at = TTL
#
# PROVISIONED 5/5 (+ GSI 5/5): tổng 10 RCU/10 WCU, nằm trong Always Free 25/25.
# Không dùng PAY_PER_REQUEST vì trang AWS Free Tier không nói on-demand có được miễn phí hay không.
resource "aws_dynamodb_table" "data" {
  name           = "${local.name}-data"
  billing_mode   = "PROVISIONED"
  read_capacity  = 5
  write_capacity = 5
  hash_key       = "pk"
  range_key      = "sk"

  attribute {
    name = "pk"
    type = "S"
  }

  attribute {
    name = "sk"
    type = "S"
  }

  attribute {
    name = "gsi1pk"
    type = "S"
  }

  attribute {
    name = "gsi1sk"
    type = "S"
  }

  global_secondary_index {
    name            = "gsi1"
    hash_key        = "gsi1pk"
    range_key       = "gsi1sk"
    projection_type = "ALL"
    read_capacity   = 5
    write_capacity  = 5
  }

  ttl {
    attribute_name = "expires_at"
    enabled        = true
  }

  # PITR tính phí theo dung lượng, tắt để giữ chi phí 0.
  point_in_time_recovery {
    enabled = false
  }
}
