import logging
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core.config import get_settings
from app.routers import monitors, status_page

settings = get_settings()
logging.basicConfig(
    level=settings.log_level,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger(settings.app_name)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    app.state.redis = Redis.from_url(settings.redis_url, decode_responses=True)
    logger.info("started env=%s redis=%s", settings.app_env, settings.redis_url)
    try:
        yield
    finally:
        await app.state.redis.aclose()
        logger.info("stopped")


app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)
app.include_router(monitors.router)
app.include_router(status_page.router)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
    allow_methods=["GET"],
    allow_headers=[],
)


@app.get("/health", tags=["system"])
async def health() -> dict[str, str]:
    """Liveness: process còn sống. Không phụ thuộc Redis."""
    return {"status": "ok"}


@app.get("/ready", tags=["system"])
async def ready() -> dict[str, str]:
    """Readiness: API + Redis sẵn sàng nhận traffic."""
    try:
        await app.state.redis.ping()
    except RedisError as exc:
        logger.error("redis ping failed: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="redis unavailable",
        ) from exc
    return {"status": "ready"}
