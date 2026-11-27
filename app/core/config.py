from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "uptime-monitor"
    app_env: str = "dev"
    log_level: str = "INFO"
    redis_url: str = "redis://redis:6379/0"

    # Health-check engine
    check_tick_seconds: int = 5
    max_concurrent_checks: int = 20
    failure_threshold: int = 2
    history_size: int = 100
    allow_private_targets: bool = False

    # API / status page
    cors_origins: str = "*"

    # Alerting (Telegram là tuỳ chọn; để trống thì chỉ log)
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""


@lru_cache
def get_settings() -> Settings:
    return Settings()
