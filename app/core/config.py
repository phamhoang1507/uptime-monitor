from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "uptime-monitor"
    app_env: str = "dev"
    log_level: str = "INFO"

    # Bắt buộc: thiếu TABLE_NAME thì app không khởi động (fail sớm, không chạy nhầm).
    table_name: str
    aws_region: str = "ap-southeast-1"

    cors_origins: str = "*"

    # Chặn số monitor để không vượt 5 RCU/5 WCU provisioned của bảng (Always Free 25/25).
    max_monitors: int = Field(default=20, ge=1, le=100)
    # Cache /status trong bộ nhớ: nhiều người xem status page cũng chỉ tốn 1 lần đọc DynamoDB / TTL.
    status_cache_seconds: int = Field(default=20, ge=0, le=300)


@lru_cache
def get_settings() -> Settings:
    return Settings()
