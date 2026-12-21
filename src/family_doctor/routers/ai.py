"""AI / OCR 解析与连通性测试路由。"""

from __future__ import annotations

import asyncio
import shutil
import tempfile
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile

from family_doctor.routers.deps import get_db, get_settings_service, get_storage, load_json_list
from family_doctor.schemas import AIParseOut, AITestOut, AITestRequest
from family_doctor.services.ai_parser import (
    AIConfigurationError,
    AIParseError,
    AIRuntimeConfig,
    ParseInputFile,
    check_connection,
    parse_medical_files,
)
from family_doctor.services.file_storage import FileStorage, FileValidationError
from family_doctor.services.settings_service import mask_api_key

router = APIRouter(prefix="/api/ai", tags=["ai"])


def _normalize_url(url: str) -> str:
    return url.strip().rstrip("/").lower()


@router.post("/parse", response_model=AIParseOut)
async def parse_attachments(
    request: Request,
    record_id: str | None = Form(default=None),
    files: Annotated[list[UploadFile] | None, File()] = None,
) -> dict:
    settings_svc = get_settings_service(request)
    runtime_cfg = await asyncio.to_thread(settings_svc.get_ai_runtime_config)
    client_factory = getattr(request.app.state, "ai_client_factory", None)

    temp_dir: Path | None = None
    inputs: list[ParseInputFile] = []

    try:
        if record_id and record_id.strip():
            db = get_db(request)
            storage = get_storage(request)

            def _load_record_inputs() -> list[ParseInputFile]:
                with db.connect() as conn:
                    row = conn.execute(
                        "SELECT attachments FROM medical_records WHERE id = ?",
                        (record_id.strip(),),
                    ).fetchone()
                if row is None:
                    raise HTTPException(status_code=404, detail="医疗记录不存在")
                loaded: list[ParseInputFile] = []
                for att in load_json_list(row["attachments"]):
                    filename = att.get("filename") or att.get("url")
                    if not filename:
                        continue
                    try:
                        path = storage.resolve_safe_path(str(filename))
                    except FileValidationError:
                        continue
                    loaded.append(
                        ParseInputFile(
                            path=path,
                            original_name=str(att.get("original_name") or path.name),
                            kind="pdf" if att.get("kind") == "pdf" else "image",
                            mime_type=str(att.get("mime_type") or ""),
                        )
                    )
                return loaded

            inputs = await asyncio.to_thread(_load_record_inputs)
        else:
            temp_dir = Path(tempfile.mkdtemp(prefix="family_doctor_ai_"))
            temp_storage = FileStorage(temp_dir)
            for upload in files or []:
                if not upload.filename:
                    await upload.close()
                    continue
                saved = await temp_storage.save_upload_file(upload)
                inputs.append(
                    ParseInputFile(
                        path=temp_storage.resolve_safe_path(saved.filename),
                        original_name=saved.original_name,
                        kind=saved.kind,
                        mime_type=saved.mime_type,
                    )
                )

        if not inputs:
            raise HTTPException(status_code=400, detail="请先上传或指定待识别的附件")

        result = await parse_medical_files(inputs, runtime_cfg, client_factory=client_factory)
        return result.to_dict()
    except HTTPException:
        raise
    except FileValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except AIConfigurationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except AIParseError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    finally:
        if temp_dir is not None and temp_dir.exists():
            shutil.rmtree(temp_dir, ignore_errors=True)


@router.post("/test", response_model=AITestOut)
async def test_ai_connection(
    request: Request,
    payload: AITestRequest | None = None,
) -> AITestOut:
    settings_svc = get_settings_service(request)
    current = await asyncio.to_thread(settings_svc.get_ai_runtime_config)
    current_masked = mask_api_key(current.api_key)

    if payload is not None:
        target_base_url = (
            payload.base_url if payload.base_url is not None else current.base_url
        ).strip()
        incoming_key = (payload.api_key or "").strip()
        url_changed = bool(current.base_url) and _normalize_url(target_base_url) != _normalize_url(
            current.base_url
        )
        if not incoming_key or incoming_key == current_masked:
            if url_changed:
                raise HTTPException(
                    status_code=400,
                    detail="修改接口地址测试连接时请重新填写完整 API Key，避免旧密钥发往新地址",
                )
            resolved_key = current.api_key
        else:
            if "****" in incoming_key:
                raise HTTPException(status_code=400, detail="请填写完整的 API Key 再测试连接")
            resolved_key = incoming_key
        runtime_cfg = AIRuntimeConfig(
            base_url=target_base_url,
            api_key=resolved_key,
            model=(payload.model if payload.model is not None else current.model).strip(),
            vision_model=(
                payload.vision_model if payload.vision_model is not None else current.vision_model
            ).strip(),
            timeout_seconds=payload.timeout_seconds or current.timeout_seconds,
            max_pdf_pages=current.max_pdf_pages,
        )
    else:
        runtime_cfg = current

    client_factory = getattr(request.app.state, "ai_client_factory", None)
    try:
        res = await check_connection(runtime_cfg, client_factory=client_factory)
    except AIConfigurationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return AITestOut(ok=res.ok, message=res.message, latency_ms=res.latency_ms, model=res.model)
