from datetime import datetime
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, model_validator


class MonitorCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    url: HttpUrl
    interval_seconds: int = Field(default=60, ge=30, le=3600)
    timeout_seconds: int = Field(default=10, ge=1, le=30)

    @model_validator(mode="after")
    def timeout_must_be_below_interval(self) -> Self:
        if self.timeout_seconds >= self.interval_seconds:
            raise ValueError("timeout_seconds must be smaller than interval_seconds")
        return self


class Monitor(BaseModel):
    id: str
    url: str
    interval_seconds: int
    timeout_seconds: int
    created_at: datetime


class AlertEvent(BaseModel):
    monitor_id: str
    url: str
    status: str
    previous_status: str | None
    status_code: int | None
    latency_ms: int | None
    error: str | None
    at: float


class MonitorStatus(BaseModel):
    id: str
    url: str
    status: str
    since: float | None
    last_check: float | None
    last_latency_ms: int | None
    last_status_code: int | None
    last_error: str | None
    uptime_pct: float | None
    latency_series: list[int | None]


class StatusResponse(BaseModel):
    generated_at: float
    overall: str
    monitors: list[MonitorStatus]
