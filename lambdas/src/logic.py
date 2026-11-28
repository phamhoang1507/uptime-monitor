"""Logic chuyển trạng thái thuần (không I/O) để dễ test."""

from dataclasses import dataclass
from typing import Mapping, Optional

UP = "UP"
DOWN = "DOWN"
UNKNOWN = "UNKNOWN"


@dataclass(frozen=True)
class Decision:
    new_status: str
    prev_status: Optional[str]
    prev_since: int
    since: int
    consecutive_failures: int
    changed: bool
    should_alert: bool


def decide(prev: Optional[Mapping], ok: bool, checked_at: int, failure_threshold: int) -> Decision:
    """Chống spam alert:
    1. Hysteresis: cần `failure_threshold` lần fail liên tiếp mới chuyển DOWN.
    2. Chỉ alert khi UP->DOWN hoặc DOWN->UP. DOWN liên tục thì không alert lại.
    """
    prev = prev or {}
    prev_status = prev.get("status") or None
    prev_since = int(prev.get("since") or 0)
    failures = 0 if ok else int(prev.get("consecutive_failures") or 0) + 1

    if ok:
        new_status = UP
    elif prev_status == DOWN or failures >= failure_threshold:
        new_status = DOWN
    else:
        new_status = prev_status or UNKNOWN

    changed = new_status != prev_status
    since = checked_at if changed else (prev_since or checked_at)
    should_alert = changed and (new_status == DOWN or prev_status == DOWN)
    return Decision(new_status, prev_status, prev_since, since, failures, changed, should_alert)
