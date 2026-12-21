"""系统设置路由：读写 AI 参数并脱敏返回 API Key。"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request

from family_doctor.routers.deps import get_settings_service
from family_doctor.schemas import AISettingsOut, AISettingsUpdate

router = APIRouter(prefix="/api/settings", tags=["settings"])


@router.get("", response_model=AISettingsOut)
def get_settings(request: Request) -> dict:
    return get_settings_service(request).get_ai_settings_public()


@router.put("", response_model=AISettingsOut)
def update_settings(payload: AISettingsUpdate, request: Request) -> dict:
    try:
        return get_settings_service(request).update_ai_settings(
            base_url=payload.base_url,
            api_key=payload.api_key,
            model=payload.model,
            vision_model=payload.vision_model,
            timeout_seconds=payload.timeout_seconds,
            max_pdf_pages=payload.max_pdf_pages,
            clear_api_key=payload.clear_api_key,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
