"""医疗记录与体检报告路由：多文件上传、原子事务更新、附件清理、指标联动与关键词检索。"""

from __future__ import annotations

import asyncio
import json
import sqlite3
import uuid
from typing import Annotated, Any

from fastapi import APIRouter, File, Form, HTTPException, Query, Request, UploadFile, status
from pydantic import ValidationError

from family_doctor.routers.deps import (
    cleanup_attachments,
    escape_like,
    get_db,
    get_storage,
    load_json_list,
    prepare_indicator_fields,
    serialize_indicator,
    serialize_record,
)
from family_doctor.schemas import DeleteOut, IndicatorInput, RecordDetailOut, RecordOut
from family_doctor.services.file_storage import FileValidationError, StoredAttachment
from family_doctor.services.indicator_normalizer import normalize_indicator_name

router = APIRouter(prefix="/api/records", tags=["records"])

_VALID_TYPES = frozenset({"report", "diagnosis", "examination", "prescription", "symptom"})


def _fetch_record_detail(conn: Any, record_id: str) -> dict[str, Any]:
    row = conn.execute(
        """
        SELECT r.*, m.name AS member_name,
               (SELECT COUNT(*) FROM checkup_indicators i WHERE i.record_id = r.id) AS indicator_count,
               (SELECT COUNT(*) FROM checkup_indicators i WHERE i.record_id = r.id AND i.status != 'normal') AS abnormal_count
        FROM medical_records r
        JOIN members m ON m.id = r.member_id
        WHERE r.id = ?
        """,
        (record_id,),
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="医疗记录不存在")
    ind_rows = conn.execute(
        """
        SELECT i.*, m.name AS member_name, r.title AS record_title, r.hospital AS hospital
        FROM checkup_indicators i
        JOIN members m ON m.id = i.member_id
        JOIN medical_records r ON r.id = i.record_id
        WHERE i.record_id = ?
        ORDER BY i.category ASC, i.created_at ASC, i.rowid ASC
        """,
        (record_id,),
    ).fetchall()
    detail = serialize_record(row)
    detail["indicators"] = [serialize_indicator(r) for r in ind_rows]
    return detail


def _parse_tags_json(tags_json: str | None) -> list[str]:
    if not tags_json or not tags_json.strip():
        return []
    try:
        raw = json.loads(tags_json)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=400, detail=f"tags_json 格式无效：{exc}") from exc
    if not isinstance(raw, list):
        raise HTTPException(status_code=400, detail="tags_json 必须为数组")
    return [str(item).strip() for item in raw if str(item).strip()]


def _parse_indicators_json(indicators_json: str | None) -> list[IndicatorInput] | None:
    if indicators_json is None or indicators_json.strip() == "":
        return None
    try:
        raw = json.loads(indicators_json)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=400, detail=f"indicators_json 格式无效：{exc}") from exc
    if not isinstance(raw, list):
        raise HTTPException(status_code=400, detail="indicators_json 必须为数组")
    parsed: list[IndicatorInput] = []
    for item in raw:
        try:
            parsed.append(IndicatorInput.model_validate(item))
        except ValidationError as exc:
            raise HTTPException(status_code=400, detail=f"指标数据校验失败：{exc}") from exc
    return parsed


def _parse_keep_ids(keep_attachment_ids: str | None) -> set[str] | None:
    if keep_attachment_ids is None or keep_attachment_ids.strip() == "":
        return None
    try:
        raw = json.loads(keep_attachment_ids)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=400, detail=f"keep_attachment_ids 格式无效：{exc}") from exc
    if not isinstance(raw, list):
        raise HTTPException(status_code=400, detail="keep_attachment_ids 必须为数组")
    return {str(item) for item in raw}


def _insert_indicators(
    conn: Any,
    *,
    record_id: str,
    member_id: str,
    default_measured_at: str | None,
    items: list[IndicatorInput],
) -> None:
    for item in items:
        prepared = prepare_indicator_fields(
            name=item.name,
            value_text=item.value_text,
            canonical_name_override=item.canonical_name,
            code=item.code,
            category=item.category,
            value_num=item.value_num,
            unit=item.unit,
            ref_low=item.ref_low,
            ref_high=item.ref_high,
            ref_range=item.ref_range,
            status=item.status,
            measured_at=item.measured_at or default_measured_at,
            notes=item.notes,
        )
        conn.execute(
            """
            INSERT INTO checkup_indicators (
                id, record_id, member_id, category, name, canonical_name, code,
                value_num, value_text, unit, ref_low, ref_high, ref_range,
                status, measured_at, notes
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                uuid.uuid4().hex,
                record_id,
                member_id,
                prepared["category"],
                prepared["name"],
                prepared["canonical_name"],
                prepared["code"],
                prepared["value_num"],
                prepared["value_text"],
                prepared["unit"],
                prepared["ref_low"],
                prepared["ref_high"],
                prepared["ref_range"],
                prepared["status"],
                prepared["measured_at"],
                prepared["notes"],
            ),
        )


@router.get("", response_model=list[RecordOut])
def list_records(
    request: Request,
    member_id: str | None = Query(default=None),
    type: str | None = Query(default=None),
    year: str | None = Query(default=None),
    q: str | None = Query(default=None),
) -> list[dict[str, Any]]:
    db = get_db(request)
    clauses: list[str] = []
    params: list[Any] = []

    if member_id:
        clauses.append("r.member_id = ?")
        params.append(member_id)
    if type:
        clauses.append("r.type = ?")
        params.append(type)
    if year:
        clauses.append("substr(COALESCE(r.visit_date, r.created_at), 1, 4) = ?")
        params.append(year.strip())
    if q and q.strip():
        keyword = q.strip()
        like = f"%{escape_like(keyword)}%"
        canonical_q, _, _ = normalize_indicator_name(keyword)
        canonical_clause = ""
        extra_params: list[Any] = []
        if canonical_q != keyword:
            canonical_clause = "OR i.canonical_name = ?"
            extra_params.append(canonical_q)
        clauses.append(
            f"""
            (
                COALESCE(r.title, '') LIKE ? ESCAPE '\\'
                OR COALESCE(r.hospital, '') LIKE ? ESCAPE '\\'
                OR COALESCE(r.department, '') LIKE ? ESCAPE '\\'
                OR COALESCE(r.doctor, '') LIKE ? ESCAPE '\\'
                OR COALESCE(r.content, '') LIKE ? ESCAPE '\\'
                OR COALESCE(r.ai_summary, '') LIKE ? ESCAPE '\\'
                OR COALESCE(r.tags, '') LIKE ? ESCAPE '\\'
                OR EXISTS (
                    SELECT 1 FROM checkup_indicators i
                    WHERE i.record_id = r.id
                      AND (
                          i.name LIKE ? ESCAPE '\\'
                          OR i.canonical_name LIKE ? ESCAPE '\\'
                          OR COALESCE(i.code, '') LIKE ? ESCAPE '\\'
                          {canonical_clause}
                      )
                )
            )
            """
        )
        params.extend([like] * 10)
        params.extend(extra_params)

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    sql = f"""
        SELECT r.*, m.name AS member_name,
               (SELECT COUNT(*) FROM checkup_indicators i WHERE i.record_id = r.id) AS indicator_count,
               (SELECT COUNT(*) FROM checkup_indicators i WHERE i.record_id = r.id AND i.status != 'normal') AS abnormal_count
        FROM medical_records r
        JOIN members m ON m.id = r.member_id
        {where_sql}
        ORDER BY COALESCE(r.visit_date, substr(r.created_at, 1, 10)) DESC, r.created_at DESC
    """
    with db.connect() as conn:
        rows = conn.execute(sql, params).fetchall()
        return [serialize_record(row) for row in rows]


@router.get("/{record_id}", response_model=RecordDetailOut)
def get_record(record_id: str, request: Request) -> dict[str, Any]:
    db = get_db(request)
    with db.connect() as conn:
        conn.execute("BEGIN")
        detail = _fetch_record_detail(conn, record_id)
        conn.commit()
        return detail


@router.post("", response_model=RecordDetailOut, status_code=status.HTTP_201_CREATED)
async def create_record(
    request: Request,
    member_id: str = Form(...),
    type: str = Form(...),
    title: str | None = Form(default=None),
    hospital: str | None = Form(default=None),
    department: str | None = Form(default=None),
    doctor: str | None = Form(default=None),
    visit_date: str | None = Form(default=None),
    content: str | None = Form(default=None),
    ai_summary: str | None = Form(default=None),
    ocr_raw: str | None = Form(default=None),
    tags_json: str | None = Form(default=None),
    indicators_json: str | None = Form(default=None),
    files: Annotated[list[UploadFile] | None, File()] = None,
) -> dict[str, Any]:
    if type not in _VALID_TYPES:
        raise HTTPException(status_code=400, detail=f"不支持的记录类型：{type}")

    tags = _parse_tags_json(tags_json)
    indicators = _parse_indicators_json(indicators_json) or []

    db = get_db(request)
    storage = get_storage(request)

    def _check_member() -> bool:
        with db.connect() as conn:
            return (
                conn.execute("SELECT 1 FROM members WHERE id = ?", (member_id,)).fetchone()
                is not None
            )

    if not await asyncio.to_thread(_check_member):
        raise HTTPException(status_code=404, detail="家庭成员不存在")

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

    record_id = uuid.uuid4().hex
    clean_date = visit_date.strip() if visit_date and visit_date.strip() else None

    def _write_record() -> dict[str, Any]:
        with db.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            if conn.execute("SELECT 1 FROM members WHERE id = ?", (member_id,)).fetchone() is None:
                raise HTTPException(status_code=404, detail="家庭成员不存在")
            conn.execute(
                """
                INSERT INTO medical_records (
                    id, member_id, type, title, hospital, department, doctor,
                    visit_date, content, ai_summary, ocr_raw, attachments, tags
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record_id,
                    member_id,
                    type,
                    title.strip() if title and title.strip() else None,
                    hospital.strip() if hospital and hospital.strip() else None,
                    department.strip() if department and department.strip() else None,
                    doctor.strip() if doctor and doctor.strip() else None,
                    clean_date,
                    content.strip() if content and content.strip() else None,
                    ai_summary.strip() if ai_summary and ai_summary.strip() else None,
                    ocr_raw.strip() if ocr_raw and ocr_raw.strip() else None,
                    json.dumps([s.to_dict() for s in saved], ensure_ascii=False),
                    json.dumps(tags, ensure_ascii=False),
                ),
            )
            if indicators:
                _insert_indicators(
                    conn,
                    record_id=record_id,
                    member_id=member_id,
                    default_measured_at=clean_date,
                    items=indicators,
                )
            detail = _fetch_record_detail(conn, record_id)
            conn.commit()
            return detail

    try:
        return await asyncio.to_thread(_write_record)
    except sqlite3.IntegrityError as exc:
        cleanup_attachments(storage, [s.to_dict() for s in saved])
        raise HTTPException(status_code=409, detail="关联数据已变化，请重试") from exc
    except BaseException:
        cleanup_attachments(storage, [s.to_dict() for s in saved])
        raise


@router.put("/{record_id}", response_model=RecordDetailOut)
async def update_record(
    record_id: str,
    request: Request,
    member_id: str | None = Form(default=None),
    type: str | None = Form(default=None),
    title: str | None = Form(default=None),
    hospital: str | None = Form(default=None),
    department: str | None = Form(default=None),
    doctor: str | None = Form(default=None),
    visit_date: str | None = Form(default=None),
    content: str | None = Form(default=None),
    ai_summary: str | None = Form(default=None),
    ocr_raw: str | None = Form(default=None),
    tags_json: str | None = Form(default=None),
    indicators_json: str | None = Form(default=None),
    keep_attachment_ids: str | None = Form(default=None),
    files: Annotated[list[UploadFile] | None, File()] = None,
) -> dict[str, Any]:
    if type is not None and type not in _VALID_TYPES:
        raise HTTPException(status_code=400, detail=f"不支持的记录类型：{type}")

    parsed_tags = _parse_tags_json(tags_json) if tags_json is not None else None
    parsed_indicators = _parse_indicators_json(indicators_json)
    keep_ids = _parse_keep_ids(keep_attachment_ids)

    db = get_db(request)
    storage = get_storage(request)

    def _check_exists() -> None:
        with db.connect() as conn:
            if (
                conn.execute("SELECT 1 FROM medical_records WHERE id = ?", (record_id,)).fetchone()
                is None
            ):
                raise HTTPException(status_code=404, detail="医疗记录不存在")
            if (
                member_id
                and conn.execute("SELECT 1 FROM members WHERE id = ?", (member_id,)).fetchone()
                is None
            ):
                raise HTTPException(status_code=404, detail="目标家庭成员不存在")

    await asyncio.to_thread(_check_exists)

    new_saved: list[StoredAttachment] = []
    try:
        for upload in files or []:
            if not upload.filename:
                await upload.close()
                continue
            new_saved.append(await storage.save_upload_file(upload))
    except FileValidationError as exc:
        cleanup_attachments(storage, [s.to_dict() for s in new_saved])
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except BaseException:
        cleanup_attachments(storage, [s.to_dict() for s in new_saved])
        raise

    def _pick_str(incoming: str | None, fallback: str | None) -> str | None:
        if incoming is None:
            return fallback
        return incoming.strip() or None

    def _apply_update() -> tuple[dict[str, Any], list[dict[str, Any]]]:
        with db.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            existing = conn.execute(
                "SELECT * FROM medical_records WHERE id = ?", (record_id,)
            ).fetchone()
            if existing is None:
                raise HTTPException(status_code=404, detail="医疗记录不存在")
            target_member_id = member_id if member_id else existing["member_id"]
            if (
                member_id
                and conn.execute("SELECT 1 FROM members WHERE id = ?", (member_id,)).fetchone()
                is None
            ):
                raise HTTPException(status_code=404, detail="目标家庭成员不存在")

            existing_attachments = load_json_list(existing["attachments"])
            if keep_ids is None:
                kept_attachments = list(existing_attachments)
                removed: list[dict[str, Any]] = []
            else:
                kept_attachments = [
                    att for att in existing_attachments if str(att.get("id")) in keep_ids
                ]
                removed = [
                    att for att in existing_attachments if str(att.get("id")) not in keep_ids
                ]

            merged_attachments = [*kept_attachments, *(s.to_dict() for s in new_saved)]
            old_visit_date = existing["visit_date"]
            final_visit_date = (
                (visit_date.strip() or None) if visit_date is not None else old_visit_date
            )
            final_tags = (
                parsed_tags if parsed_tags is not None else load_json_list(existing["tags"])
            )

            conn.execute(
                """
                UPDATE medical_records
                SET member_id = ?, type = ?, title = ?, hospital = ?, department = ?,
                    doctor = ?, visit_date = ?, content = ?, ai_summary = ?, ocr_raw = ?,
                    attachments = ?, tags = ?, updated_at = datetime('now', 'localtime')
                WHERE id = ?
                """,
                (
                    target_member_id,
                    type or existing["type"],
                    _pick_str(title, existing["title"]),
                    _pick_str(hospital, existing["hospital"]),
                    _pick_str(department, existing["department"]),
                    _pick_str(doctor, existing["doctor"]),
                    final_visit_date,
                    _pick_str(content, existing["content"]),
                    _pick_str(ai_summary, existing["ai_summary"]),
                    _pick_str(ocr_raw, existing["ocr_raw"]),
                    json.dumps(merged_attachments, ensure_ascii=False),
                    json.dumps(final_tags, ensure_ascii=False),
                    record_id,
                ),
            )
            if parsed_indicators is not None:
                conn.execute("DELETE FROM checkup_indicators WHERE record_id = ?", (record_id,))
                _insert_indicators(
                    conn,
                    record_id=record_id,
                    member_id=target_member_id,
                    default_measured_at=final_visit_date,
                    items=parsed_indicators,
                )
            else:
                if target_member_id != existing["member_id"]:
                    conn.execute(
                        "UPDATE checkup_indicators SET member_id = ? WHERE record_id = ?",
                        (target_member_id, record_id),
                    )
                if visit_date is not None and final_visit_date != old_visit_date:
                    conn.execute(
                        """
                        UPDATE checkup_indicators
                        SET measured_at = ?
                        WHERE record_id = ? AND (measured_at IS NULL OR measured_at = ?)
                        """,
                        (final_visit_date, record_id, old_visit_date),
                    )
            detail = _fetch_record_detail(conn, record_id)
            conn.commit()
            return detail, removed

    try:
        detail, removed_attachments = await asyncio.to_thread(_apply_update)
    except sqlite3.IntegrityError as exc:
        cleanup_attachments(storage, [s.to_dict() for s in new_saved])
        raise HTTPException(status_code=409, detail="关联数据已变化，请重试") from exc
    except BaseException:
        cleanup_attachments(storage, [s.to_dict() for s in new_saved])
        raise

    cleanup_attachments(storage, removed_attachments)
    return detail


@router.delete("/{record_id}", response_model=DeleteOut)
def delete_record(record_id: str, request: Request) -> DeleteOut:
    db = get_db(request)
    storage = get_storage(request)
    with db.connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute(
            "SELECT attachments FROM medical_records WHERE id = ?",
            (record_id,),
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="医疗记录不存在")
        attachments = load_json_list(row["attachments"])
        cursor = conn.execute("DELETE FROM medical_records WHERE id = ?", (record_id,))
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="医疗记录不存在")
        conn.commit()
    cleanup_attachments(storage, attachments)
    return DeleteOut(deleted=True)
