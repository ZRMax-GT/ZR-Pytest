"""健康检查接口：压测前先打这个确认服务活着，也方便做冒烟。"""

from __future__ import annotations

import time
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Request

from app.config import Settings
from app.dependencies import get_app_settings, get_file_store, get_store
from app.file_store import FileStore
from app.models import HealthResponse
from app.storage import JsonItemStore

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse, summary="健康检查")
def health(
    request: Request,
    settings: Settings = Depends(get_app_settings),
    store: JsonItemStore = Depends(get_store),
    file_store: FileStore = Depends(get_file_store),
) -> HealthResponse:
    return HealthResponse(
        status="ok",
        app=settings.app_name,
        version=settings.version,
        time=datetime.now(timezone.utc),
        uptime_seconds=round(time.time() - getattr(request.app.state, "start_time", time.time()), 3),
        data_file=str(store.path),
        items_count=store.count(),
        files_count=file_store.count(),
    )
