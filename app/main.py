import logging
from contextlib import asynccontextmanager
from typing import AsyncIterator

from botocore.exceptions import BotoCoreError, ClientError
from fastapi import FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.db import Dynamo
from app.repository import MonitorRepository
from app.routers import monitors, status_page
from app.status_service import StatusCache

settings = get_settings()
logging.basicConfig(
    level=settings.log_level,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger(settings.app_name)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    db = Dynamo(settings.aws_region, settings.table_name)
    app.state.db = db
    app.state.repo = MonitorRepository(db, settings.max_monitors)
    app.state.status_cache = StatusCache(settings.status_cache_seconds)
    logger.info(
        "started env=%s table=%s region=%s", settings.app_env, settings.table_name, settings.aws_region
    )
    yield
    logger.info("stopped")


app = FastAPI(title=settings.app_name, version="0.2.0", lifespan=lifespan)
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
    """Liveness: process còn sống. Không phụ thuộc DynamoDB."""
    return {"status": "ok"}


@app.get("/ready", tags=["system"])
def ready(request: Request) -> dict[str, str]:
    """Readiness: gọi được DynamoDB và bảng tồn tại (cần quyền dynamodb:DescribeTable)."""
    db: Dynamo = request.app.state.db
    try:
        db.resource().meta.client.describe_table(TableName=db.table_name)
    except (ClientError, BotoCoreError) as exc:
        logger.error("dynamodb check failed: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="dynamodb unavailable",
        ) from exc
    return {"status": "ready"}
