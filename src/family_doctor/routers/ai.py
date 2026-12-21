"""AI / OCR 解析、一键识别入库、批量异步导入队列与连通性测试路由。"""

from __future__ import annotations

import asyncio
import json
import shutil
import sqlite3
import tempfile
import uuid
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, File, Form, HTTPException, Query, Request, UploadFile, status

from family_doctor.routers.deps import (
    cleanup_attachments,
    get_db,
    get_settings_service,
    get_storage,
    load_json_list,
)
from family_doctor.schemas import (
    AIImportOut,
    AIParseOut,
    AITestOut,
    AITestRequest,
    DeleteOut,
    ImportBatchCreate,
    ImportBatchDetailOut,
    ImportBatchFilesOut,
    ImportBatchSummaryOut,
    ImportTaskAssignMemberRequest,
    ImportTaskAssignOut,
)
from family_doctor.services.ai_parser import (
    AIConfigurationError,
    AIParseError,
    AIRuntimeConfig,
    ParseInputFile,
    _validate_config,
    check_connection,
    match_member_by_name,
    parse_medical_files,
)
from family_doctor.services.batch_importer import (
    assign_task_member_in_tx,
    fetch_batch_detail,
    fetch_batch_summary,
    list_batch_summaries,
    persist_parsed_record,
    recompute_batch_status,
    serialize_task_row,
)
from family_doctor.services.file_storage import FileStorage, FileValidationError, StoredAttachment
from family_doctor.services.settings_service import mask_api_key

router = APIRouter(prefix="/api/ai", tags=["ai"])

_VALID_TYPES = frozenset({"report", "diagnosis", "examination", "prescription", "symptom"})


def _normalize_url(url: str) -> str:
    return url.strip().rstrip("/").lower()


def _get_batch_worker(request: Request) -> Any:
    return getattr(request.app.state, "batch_worker", None)


@router.post("/parse", response_model=AIParseOut)
async def parse_attachments(
    request: Request,
    record_id: str | None = Form(default=None),
    files: Annotated[list[UploadFile] | None, File()] = None,
) -> dict[str, Any]:
    settings_svc = get_settings_service(request)
    runtime_cfg = await asyncio.to_thread(settings_svc.get_ai_runtime_config)
    client_factory = getattr(request.app.state, "ai_client_factory", None)
    db = get_db(request)

    temp_dir: Path | None = None
    inputs: list[ParseInputFile] = []

    try:
        if record_id and record_id.strip():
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
        parsed_dict = result.to_dict()

        def _match_member() -> dict[str, Any] | None:
            with db.connect() as conn:
                rows = conn.execute(
                    "SELECT id, name FROM members ORDER BY created_at ASC"
                ).fetchall()
            matched = match_member_by_name(rows, result.patient_name)
            return dict(matched) if matched is not None else None

        matched_member = await asyncio.to_thread(_match_member)
        parsed_dict["matched_member_id"] = matched_member["id"] if matched_member else None
        parsed_dict["matched_member_name"] = matched_member["name"] if matched_member else None
        return parsed_dict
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


@router.post("/import", response_model=AIImportOut)
async def import_attachments(
    request: Request,
    files: Annotated[list[UploadFile] | None, File()] = None,
    member_id: str | None = Form(default=None),
    type: str | None = Form(default=None),
    auto_create_member: bool = Form(default=False),
    merge_same_visit: bool = Form(default=True),
) -> dict[str, Any]:
    """一键上传附件 → AI 识别（含姓名）→ 严格匹配已有成员 → 入库或同次就诊合并。"""
    explicit_member_id = member_id.strip() if member_id and member_id.strip() else None
    requested_type = type.strip() if type and type.strip() else None
    if requested_type is not None and requested_type not in _VALID_TYPES:
        raise HTTPException(status_code=400, detail=f"不支持的记录类型：{requested_type}")

    db = get_db(request)
    storage = get_storage(request)
    settings_svc = get_settings_service(request)
    runtime_cfg = await asyncio.to_thread(settings_svc.get_ai_runtime_config)
    client_factory = getattr(request.app.state, "ai_client_factory", None)

    try:
        _validate_config(runtime_cfg)
    except AIConfigurationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if explicit_member_id:

        def _check_member() -> bool:
            with db.connect() as conn:
                return (
                    conn.execute(
                        "SELECT 1 FROM members WHERE id = ?",
                        (explicit_member_id,),
                    ).fetchone()
                    is not None
                )

        if not await asyncio.to_thread(_check_member):
            raise HTTPException(status_code=404, detail="指定的家庭成员不存在")

    saved: list[StoredAttachment] = []
    try:
        for upload in files or []:
            if not upload.filename:
                await upload.close()
                continue
            saved.append(await storage.save_upload_file(upload))
    except FileValidationError as exc:
        cleanup_attachments(storage, [s.to_dict() for s in saved])
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except BaseException:
        cleanup_attachments(storage, [s.to_dict() for s in saved])
        raise

    if not saved:
        raise HTTPException(status_code=400, detail="请先上传至少一张图片或 PDF 文件")

    saved_dicts = [s.to_dict() for s in saved]
    inputs = [
        ParseInputFile(
            path=storage.resolve_safe_path(s.filename),
            original_name=s.original_name,
            kind=s.kind,
            mime_type=s.mime_type,
        )
        for s in saved
    ]

    try:
        result = await parse_medical_files(
            inputs,
            runtime_cfg,
            client_factory=client_factory,
            default_type=requested_type or "report",
        )
    except AIConfigurationError as exc:
        cleanup_attachments(storage, saved_dicts)
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except AIParseError as exc:
        cleanup_attachments(storage, saved_dicts)
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except BaseException:
        cleanup_attachments(storage, saved_dicts)
        raise

    parsed_dict = result.to_dict()
    fallback_title = Path(saved[0].original_name).stem.strip() or None

    def _persist_import() -> tuple[str, dict[str, Any] | None, str, bool, str | None, str | None]:
        with db.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            member_rows = conn.execute(
                "SELECT id, name FROM members ORDER BY created_at ASC"
            ).fetchall()

            target_member_id: str | None = None
            target_member_name: str | None = None
            member_action = "needs_selection"

            if explicit_member_id:
                row = conn.execute(
                    "SELECT id, name FROM members WHERE id = ?",
                    (explicit_member_id,),
                ).fetchone()
                if row is None:
                    raise HTTPException(status_code=404, detail="指定的家庭成员不存在")
                target_member_id = str(row["id"])
                target_member_name = str(row["name"])
                member_action = "specified"
            elif result.patient_name:
                matched = match_member_by_name(member_rows, result.patient_name)
                if matched is not None:
                    target_member_id = str(matched["id"])
                    target_member_name = str(matched["name"])
                    member_action = "matched"
                elif auto_create_member:
                    new_member_id = uuid.uuid4().hex
                    conn.execute(
                        "INSERT INTO members (id, name, gender) VALUES (?, ?, ?)",
                        (new_member_id, result.patient_name, result.patient_gender),
                    )
                    target_member_id = new_member_id
                    target_member_name = result.patient_name
                    member_action = "created"

            if target_member_id is None:
                conn.rollback()
                return "needs_member", None, "needs_selection", False, None, None

            detail, merged = persist_parsed_record(
                conn,
                member_id=target_member_id,
                parsed=parsed_dict,
                attachments=saved_dicts,
                fallback_title=fallback_title,
                merge_same_visit=merge_same_visit,
                default_type=requested_type or "report",
            )
            conn.commit()
            return "created", detail, member_action, merged, target_member_id, target_member_name

    try:
        (
            import_status,
            record_detail,
            member_action,
            merged_into_existing,
            matched_id,
            matched_name,
        ) = await asyncio.to_thread(_persist_import)
    except sqlite3.IntegrityError as exc:
        cleanup_attachments(storage, saved_dicts)
        raise HTTPException(status_code=409, detail="关联数据已变化，请重试") from exc
    except BaseException:
        cleanup_attachments(storage, saved_dicts)
        raise

    if import_status == "needs_member":
        cleanup_attachments(storage, saved_dicts)

    parsed_dict["matched_member_id"] = matched_id
    parsed_dict["matched_member_name"] = matched_name
    return {
        "status": import_status,
        "record": record_detail,
        "parsed": parsed_dict,
        "member_action": member_action,
        "merged_into_existing": merged_into_existing,
        "warnings": result.warnings,
    }


@router.post("/batches", response_model=ImportBatchSummaryOut, status_code=status.HTTP_201_CREATED)
async def create_import_batch(
    request: Request,
    payload: ImportBatchCreate | None = None,
) -> dict[str, Any]:
    """创建批量异步 AI 导入批次。"""
    settings_svc = get_settings_service(request)
    runtime_cfg = await asyncio.to_thread(settings_svc.get_ai_runtime_config)
    try:
        _validate_config(runtime_cfg)
    except AIConfigurationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    body = payload or ImportBatchCreate()
    explicit_member_id = (
        body.member_id.strip() if body.member_id and body.member_id.strip() else None
    )
    db = get_db(request)

    def _create() -> dict[str, Any]:
        with db.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            if (
                explicit_member_id
                and conn.execute(
                    "SELECT 1 FROM members WHERE id = ?",
                    (explicit_member_id,),
                ).fetchone()
                is None
            ):
                raise HTTPException(status_code=404, detail="指定的家庭成员不存在")
            batch_id = uuid.uuid4().hex
            conn.execute(
                """
                INSERT INTO import_batches (id, status, merge_same_visit, explicit_member_id, total_count)
                VALUES (?, 'queued', ?, ?, 0)
                """,
                (batch_id, 1 if body.merge_same_visit else 0, explicit_member_id),
            )
            summary = fetch_batch_summary(conn, batch_id)
            conn.commit()
            return summary

    return await asyncio.to_thread(_create)


@router.post("/batches/{batch_id}/files", response_model=ImportBatchFilesOut)
async def upload_batch_files(
    batch_id: str,
    request: Request,
    files: Annotated[list[UploadFile] | None, File()] = None,
) -> dict[str, Any]:
    """向批次追加一批文件并入队触发后台 Worker（单文件异常不中断同批其他文件）。"""
    db = get_db(request)
    storage = get_storage(request)

    def _check_batch() -> None:
        with db.connect() as conn:
            if (
                conn.execute("SELECT 1 FROM import_batches WHERE id = ?", (batch_id,)).fetchone()
                is None
            ):
                raise HTTPException(status_code=404, detail="批量导入批次不存在")

    await asyncio.to_thread(_check_batch)

    saved: list[StoredAttachment] = []
    rejected: list[str] = []
    try:
        for upload in files or []:
            orig_name = upload.filename or "未命名文件"
            if not upload.filename:
                await upload.close()
                continue
            try:
                stored = await storage.save_upload_file(upload)
                saved.append(stored)
            except FileValidationError as exc:
                rejected.append(f"{orig_name}：{exc}")
    except BaseException:
        cleanup_attachments(storage, [s.to_dict() for s in saved])
        raise

    if not saved and not rejected:
        raise HTTPException(status_code=400, detail="请至少选择一个文件")

    saved_dicts = [s.to_dict() for s in saved]

    def _insert_tasks() -> tuple[dict[str, Any], list[dict[str, Any]]]:
        with db.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            if (
                conn.execute("SELECT 1 FROM import_batches WHERE id = ?", (batch_id,)).fetchone()
                is None
            ):
                raise HTTPException(status_code=404, detail="批量导入批次不存在")
            task_ids: list[str] = []
            for stored in saved:
                tid = uuid.uuid4().hex
                conn.execute(
                    """
                    INSERT INTO import_tasks (id, batch_id, original_name, attachment_json, status)
                    VALUES (?, ?, ?, ?, 'pending')
                    """,
                    (
                        tid,
                        batch_id,
                        stored.original_name,
                        json.dumps(stored.to_dict(), ensure_ascii=False),
                    ),
                )
                task_ids.append(tid)
            recompute_batch_status(conn, batch_id)
            added_tasks: list[dict[str, Any]] = []
            if task_ids:
                placeholders = ",".join("?" for _ in task_ids)
                rows = conn.execute(
                    f"""
                    SELECT
                        t.*,
                        NULL AS record_title,
                        NULL AS record_type,
                        NULL AS record_visit_date,
                        NULL AS record_hospital,
                        NULL AS record_member_id,
                        NULL AS record_member_name
                    FROM import_tasks t
                    WHERE t.id IN ({placeholders})
                    ORDER BY t.created_at ASC, t.rowid ASC
                    """,
                    task_ids,
                ).fetchall()
                added_tasks = [serialize_task_row(r) for r in rows]
            summary = fetch_batch_summary(conn, batch_id)
            conn.commit()
            return summary, added_tasks

    try:
        summary, added_tasks = await asyncio.to_thread(_insert_tasks)
    except BaseException:
        cleanup_attachments(storage, saved_dicts)
        raise

    if added_tasks:
        worker = _get_batch_worker(request)
        if worker is not None:
            worker.notify()

    return {
        "batch": summary,
        "added_tasks": added_tasks,
        "rejected": rejected,
    }


@router.get("/batches", response_model=list[ImportBatchSummaryOut])
def list_import_batches(
    request: Request,
    limit: int = Query(default=20, ge=1, le=100),
) -> list[dict[str, Any]]:
    db = get_db(request)
    with db.connect() as conn:
        return list_batch_summaries(conn, limit=limit)


@router.get("/batches/{batch_id}", response_model=ImportBatchDetailOut)
def get_import_batch(batch_id: str, request: Request) -> dict[str, Any]:
    db = get_db(request)
    with db.connect() as conn:
        return fetch_batch_detail(conn, batch_id)


@router.post(
    "/batches/{batch_id}/tasks/{task_id}/assign-member",
    response_model=ImportTaskAssignOut,
)
async def assign_batch_task_member(
    batch_id: str,
    task_id: str,
    payload: ImportTaskAssignMemberRequest,
    request: Request,
) -> dict[str, Any]:
    db = get_db(request)

    def _assign() -> tuple[int, dict[str, Any]]:
        with db.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            assigned_count, detail = assign_task_member_in_tx(
                conn,
                batch_id=batch_id,
                task_id=task_id,
                member_id=payload.member_id,
                new_member_name=payload.new_member_name,
                new_member_gender=payload.new_member_gender,
                apply_to_same_name=payload.apply_to_same_name,
            )
            conn.commit()
            return assigned_count, detail

    assigned_count, detail = await asyncio.to_thread(_assign)
    return {"assigned_count": assigned_count, "batch": detail}


@router.post(
    "/batches/{batch_id}/tasks/{task_id}/retry",
    response_model=ImportBatchDetailOut,
)
async def retry_batch_task(batch_id: str, task_id: str, request: Request) -> dict[str, Any]:
    db = get_db(request)

    def _retry() -> dict[str, Any]:
        with db.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT status FROM import_tasks WHERE id = ? AND batch_id = ?",
                (task_id, batch_id),
            ).fetchone()
            if row is None:
                raise HTTPException(status_code=404, detail="导入任务不存在")
            if str(row["status"]) != "failed":
                raise HTTPException(status_code=400, detail="仅支持重试失败的任务")
            conn.execute(
                """
                UPDATE import_tasks
                SET status = 'pending', error_message = NULL, updated_at = datetime('now', 'localtime')
                WHERE id = ?
                """,
                (task_id,),
            )
            recompute_batch_status(conn, batch_id)
            detail = fetch_batch_detail(conn, batch_id)
            conn.commit()
            return detail

    detail = await asyncio.to_thread(_retry)
    worker = _get_batch_worker(request)
    if worker is not None:
        worker.notify()
    return detail


@router.post("/batches/{batch_id}/retry-failed", response_model=ImportBatchDetailOut)
async def retry_all_failed_tasks(batch_id: str, request: Request) -> dict[str, Any]:
    db = get_db(request)

    def _retry_all() -> tuple[int, dict[str, Any]]:
        with db.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            if (
                conn.execute("SELECT 1 FROM import_batches WHERE id = ?", (batch_id,)).fetchone()
                is None
            ):
                raise HTTPException(status_code=404, detail="批量导入批次不存在")
            cur = conn.execute(
                """
                UPDATE import_tasks
                SET status = 'pending', error_message = NULL, updated_at = datetime('now', 'localtime')
                WHERE batch_id = ? AND status = 'failed'
                """,
                (batch_id,),
            )
            recompute_batch_status(conn, batch_id)
            detail = fetch_batch_detail(conn, batch_id)
            conn.commit()
            return cur.rowcount, detail

    reset_count, detail = await asyncio.to_thread(_retry_all)
    if reset_count > 0:
        worker = _get_batch_worker(request)
        if worker is not None:
            worker.notify()
    return detail


@router.delete("/batches/{batch_id}/tasks/{task_id}", response_model=ImportBatchDetailOut)
def delete_batch_task(batch_id: str, task_id: str, request: Request) -> dict[str, Any]:
    db = get_db(request)
    storage = get_storage(request)
    to_cleanup: list[dict[str, Any]] = []
    with db.connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute(
            "SELECT status, attachment_json FROM import_tasks WHERE id = ? AND batch_id = ?",
            (task_id, batch_id),
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="导入任务不存在")
        task_status = str(row["status"])
        if task_status == "processing":
            raise HTTPException(status_code=409, detail="任务正在识别中，请稍后再删除")
        if task_status != "completed":
            try:
                att = json.loads(row["attachment_json"])
            except json.JSONDecodeError:
                att = None
            if isinstance(att, dict):
                to_cleanup.append(att)
        conn.execute("DELETE FROM import_tasks WHERE id = ?", (task_id,))
        recompute_batch_status(conn, batch_id)
        detail = fetch_batch_detail(conn, batch_id)
        conn.commit()
    if to_cleanup:
        cleanup_attachments(storage, to_cleanup)
    return detail


@router.delete("/batches/{batch_id}", response_model=DeleteOut)
def delete_import_batch(batch_id: str, request: Request) -> DeleteOut:
    db = get_db(request)
    storage = get_storage(request)
    to_cleanup: list[dict[str, Any]] = []
    with db.connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        if (
            conn.execute("SELECT 1 FROM import_batches WHERE id = ?", (batch_id,)).fetchone()
            is None
        ):
            raise HTTPException(status_code=404, detail="批量导入批次不存在")
        processing_cnt = int(
            conn.execute(
                "SELECT COUNT(*) FROM import_tasks WHERE batch_id = ? AND status = 'processing'",
                (batch_id,),
            ).fetchone()[0]
        )
        if processing_cnt > 0:
            raise HTTPException(status_code=409, detail="批次仍有任务正在识别中，请等待完成再删除")
        rows = conn.execute(
            "SELECT attachment_json FROM import_tasks WHERE batch_id = ? AND status != 'completed'",
            (batch_id,),
        ).fetchall()
        for row in rows:
            try:
                att = json.loads(row["attachment_json"])
            except json.JSONDecodeError:
                att = None
            if isinstance(att, dict):
                to_cleanup.append(att)
        conn.execute("DELETE FROM import_batches WHERE id = ?", (batch_id,))
        conn.commit()
    if to_cleanup:
        cleanup_attachments(storage, to_cleanup)
    return DeleteOut(deleted=True)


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
