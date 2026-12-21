"""健康检查路由。"""

from __future__ import annotations

from fastapi import APIRouter, Request

from family_doctor.routers.deps import get_config, get_db, get_settings_service
from family_doctor.schemas import HealthOut

router = APIRouter(prefix="/api", tags=["health"])


@router.get("/health", response_model=HealthOut)
def health_check(request: Request) -> HealthOut:
    db = get_db(request)
    cfg = get_config(request)
    settings_svc = get_settings_service(request)
    db_ok = db.ping()
    ai_configured = settings_svc.get_ai_settings_public()["configured"]
    return HealthOut(
        status="ok",
        db_ok=db_ok,
        ai_configured=ai_configured,
        data_dir=str(cfg.data_dir),
    )
