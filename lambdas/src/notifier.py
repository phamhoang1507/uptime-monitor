"""Lambda notifier: SQS -> SNS (email) + Telegram (best-effort)."""

import json
import logging
import os
import urllib.error
import urllib.request
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

import boto3

logger = logging.getLogger()
logger.setLevel(os.environ.get("LOG_LEVEL", "INFO"))

_sns = None


def _get_sns():
    global _sns
    if _sns is None:
        _sns = boto3.client("sns")
    return _sns


def format_message(event: Dict[str, Any]) -> str:
    when = datetime.fromtimestamp(int(event["at"]), tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    if event["status"] == "DOWN":
        reason = event.get("error") or f"http_{event.get('status_code')}"
        return f"🔴 DOWN: {event['url']}\nReason: {reason}\nAt: {when}"
    return f"🟢 RECOVERED: {event['url']}\nLatency: {event.get('latency_ms')} ms\nAt: {when}"


def format_subject(event: Dict[str, Any]) -> str:
    host = urlparse(event["url"]).hostname or "unknown"
    label = "DOWN" if event["status"] == "DOWN" else "RECOVERED"
    # SNS Subject: ASCII in được, tối đa 100 ký tự, không xuống dòng.
    subject = f"[uptime] {label} {host}"
    return subject.encode("ascii", "replace").decode("ascii")[:100]


def send_telegram(text: str) -> None:
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "")
    if not token or not chat_id:
        return
    body = json.dumps({"chat_id": chat_id, "text": text}).encode()
    request = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/sendMessage",
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    for attempt in (1, 2):
        try:
            with urllib.request.urlopen(request, timeout=8) as resp:
                if resp.status == 200:
                    return
                logger.error("telegram http %s (attempt %s)", resp.status, attempt)
        except urllib.error.HTTPError as exc:
            logger.error("telegram http %s (attempt %s)", exc.code, attempt)
        except Exception as exc:  # không log exc đầy đủ: message có thể chứa URL kèm bot token
            logger.error("telegram failed %s (attempt %s)", type(exc).__name__, attempt)


def handler(event: Dict[str, Any], context: Any) -> Dict[str, List[Dict[str, str]]]:
    topic_arn = os.environ["SNS_TOPIC_ARN"]
    failures: List[Dict[str, str]] = []
    for record in event.get("Records", []):
        message_id = record["messageId"]
        try:
            alert = json.loads(record["body"])
            text = format_message(alert)
            logger.warning("ALERT %s", text.replace("\n", " | "))
            _get_sns().publish(TopicArn=topic_arn, Subject=format_subject(alert), Message=text)
        except (KeyError, ValueError):
            logger.exception("dropping malformed alert id=%s", message_id)
            continue  # payload hỏng: retry cũng vô ích, bỏ qua để khỏi vào DLQ vô nghĩa
        except Exception:
            logger.exception("sns publish failed id=%s", message_id)
            failures.append({"itemIdentifier": message_id})
            continue
        send_telegram(text)  # best-effort: lỗi Telegram không làm gửi lại email
    return {"batchItemFailures": failures}
