"""FastAPI 应用装配、附件托管与前端静态资源 SPA 回退。"""

from __future__ import annotations

import logging
import sqlite3
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from family_doctor.config import AppConfig, load_config
from family_doctor.database import Database
from family_doctor.routers import (
    ai,
    backup,
    health,
    indicators,
    medications,
    members,
    records,
    settings,
    symptoms,
)
from family_doctor.services.batch_importer import BatchImportWorker
from family_doctor.services.file_storage import FileStorage
from family_doctor.services.settings_service import SettingsService

logger = logging.getLogger(__name__)


def _resolve_static_dir(config: AppConfig, *, auto_detect: bool) -> Path | None:
    if config.static_dir is not None:
        return config.static_dir if (config.static_dir / "index.html").is_file() else None
    if auto_detect:
        default_dist = Path("frontend") / "dist"
        if (default_dist / "index.html").is_file():
            return default_dist
    return None


def create_app(
    config: AppConfig | None = None,
    *,
    ai_client_factory: Callable[..., Any] | None = None,
) -> FastAPI:
    """构建完整 FastAPI 应用实例，便于生产启动与集成测试隔离。"""
    auto_detect_static = config is None
    cfg = config if config is not None else load_config()

    data_dir = cfg.data_dir
    db = Database(data_dir / "family-doctor.db")
    db.initialize()
    storage = FileStorage(data_dir / "uploads")
    settings_service = SettingsService(db, cfg)
    batch_worker = BatchImportWorker(
        db,
        storage,
        settings_service,
        ai_client_factory=ai_client_factory,
    )

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        await batch_worker.start()
        try:
            yield
        finally:
            await batch_worker.stop()
            try:
                db.checkpoint()
            except (sqlite3.Error, OSError) as exc:
                logger.warning("SQLite WAL checkpoint on shutdown failed: %s", exc)

    app = FastAPI(
        title="家庭医生 · 家庭健康档案",
        version="0.2.0",
        lifespan=lifespan,
    )
    app.state.config = cfg
    app.state.db = db
    app.state.storage = storage
    app.state.settings_service = settings_service
    app.state.batch_worker = batch_worker
    app.state.ai_client_factory = ai_client_factory

    app.include_router(health.router)
    app.include_router(members.router)
    app.include_router(records.router)
    app.include_router(indicators.router)
    app.include_router(symptoms.router)
    app.include_router(medications.router)
    app.include_router(ai.router)
    app.include_router(settings.router)
    app.include_router(backup.router)

    app.mount("/uploads", StaticFiles(directory=storage.uploads_dir), name="uploads")

    static_dir = _resolve_static_dir(cfg, auto_detect=auto_detect_static)
    if static_dir is not None:
        static_root = static_dir.resolve()
        index_html = static_root / "index.html"

        @app.get("/{full_path:path}", include_in_schema=False)
        def serve_spa(full_path: str) -> FileResponse:
            if (
                full_path == "api"
                or full_path.startswith("api/")
                or full_path == "uploads"
                or full_path.startswith("uploads/")
            ):
                raise HTTPException(status_code=404, detail="Not Found")
            if full_path:
                candidate = (static_root / full_path).resolve()
                if candidate.is_relative_to(static_root) and candidate.is_file():
                    return FileResponse(candidate)
            return FileResponse(index_html)

    return app
