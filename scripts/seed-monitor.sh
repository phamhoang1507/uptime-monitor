#!/usr/bin/env bash
# Thêm 1 monitor vào DynamoDB (tạm thời, trước khi API chuyển sang DynamoDB).
# Dùng: scripts/seed-monitor.sh <url> [interval_seconds=60] [timeout_seconds=10]
set -euo pipefail

URL="${1:?usage: $0 <url> [interval_seconds] [timeout_seconds]}"
INTERVAL="${2:-60}"
TIMEOUT="${3:-10}"
TF_DIR="$(cd "$(dirname "$0")/../infra/terraform/stack" && pwd)"
TABLE="${TABLE_NAME:-$(terraform -chdir="$TF_DIR" output -raw dynamodb_table_name)}"

ITEM="$(python3 - "$URL" "$INTERVAL" "$TIMEOUT" <<'PY'
import json, sys, uuid
from datetime import datetime, timezone

url, interval, timeout = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
if not url.startswith(("http://", "https://")):
    sys.exit("url phải bắt đầu bằng http:// hoặc https://")
if not (30 <= interval <= 3600 and 1 <= timeout <= 30 and timeout < interval):
    sys.exit("interval 30-3600, timeout 1-30 và timeout < interval")
mid = uuid.uuid4().hex
now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
print(json.dumps({
    "pk": {"S": f"MON#{mid}"}, "sk": {"S": "META"}, "id": {"S": mid}, "url": {"S": url},
    "interval_seconds": {"N": str(interval)}, "timeout_seconds": {"N": str(timeout)},
    "created_at": {"S": now}, "gsi1pk": {"S": "MONITOR"}, "gsi1sk": {"S": now},
}))
PY
)"

aws dynamodb put-item --table-name "$TABLE" --item "$ITEM"
echo "$ITEM" | python3 -c 'import json,sys; d=json.load(sys.stdin); print("added", d["id"]["S"], d["url"]["S"])'
