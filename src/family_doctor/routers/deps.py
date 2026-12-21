"""路由公共辅助函数与依赖获取。"""

from __future__ import annotations

import json
import sqlite3
import uuid
from collections.abc import Sequence
from typing import Any

from fastapi import HTTPException, Request

from family_doctor.config import AppConfig
from family_doctor.database import Database
from family_doctor.schemas import IndicatorInput
from family_doctor.services.file_storage import FileStorage
from family_doctor.services.indicator_normalizer import (
    evaluate_indicator_status,
    normalize_indicator_name,
    parse_numeric_value,
    parse_reference_range,
)
from family_doctor.services.settings_service import SettingsService


def get_db(request: Request) -> Database:
    return request.app.state.db


def get_storage(request: Request) -> FileStorage:
    return request.app.state.storage


def get_settings_service(request: Request) -> SettingsService:
    return request.app.state.settings_service


def get_config(request: Request) -> AppConfig:
    return request.app.state.config


def load_json_list(raw: str | None) -> list[Any]:
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        return []
    return parsed if isinstance(parsed, list) else []


def serialize_indicator(row: sqlite3.Row) -> dict[str, Any]:
    keys = set(row.keys())
    return {
        "id": row["id"],
        "record_id": row["record_id"],
        "member_id": row["member_id"],
        "member_name": row["member_name"] if "member_name" in keys else None,
        "record_title": row["record_title"] if "record_title" in keys else None,
        "hospital": row["hospital"] if "hospital" in keys else None,
        "category": row["category"],
        "name": row["name"],
        "canonical_name": row["canonical_name"],
        "code": row["code"],
        "value_num": row["value_num"],
        "value_text": row["value_text"],
        "unit": row["unit"],
        "ref_low": row["ref_low"],
        "ref_high": row["ref_high"],
        "ref_range": row["ref_range"],
        "status": row["status"],
        "measured_at": row["measured_at"],
        "notes": row["notes"],
        "created_at": row["created_at"],
    }


def escape_like(text: str) -> str:
    """转义 SQLite LIKE 通配符 %、_、\\，配合 ESCAPE '\\' 使用。"""
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def serialize_record(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "member_id": row["member_id"],
        "member_name": row["member_name"],
        "type": row["type"],
        "title": row["title"],
        "hospital": row["hospital"],
        "department": row["department"],
        "doctor": row["doctor"],
        "visit_date": row["visit_date"],
        "content": row["content"],
        "ai_summary": row["ai_summary"],
        "ocr_raw": row["ocr_raw"],
        "attachments": load_json_list(row["attachments"]),
        "tags": load_json_list(row["tags"]),
        "indicator_count": int(row["indicator_count"]),
        "abnormal_count": int(row["abnormal_count"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def serialize_symptom(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "member_id": row["member_id"],
        "member_name": row["member_name"],
        "symptom": row["symptom"],
        "severity": row["severity"],
        "body_parts": load_json_list(row["body_parts"]),
        "description": row["description"],
        "triggers": row["triggers"],
        "relief_methods": row["relief_methods"],
        "logged_at": row["logged_at"],
        "created_at": row["created_at"],
    }


def serialize_medication(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "member_id": row["member_id"],
        "member_name": row["member_name"],
        "record_id": row["record_id"],
        "name": row["name"],
        "dosage": row["dosage"],
        "frequency": row["frequency"],
        "start_date": row["start_date"],
        "end_date": row["end_date"],
        "notes": row["notes"],
        "is_active": bool(row["is_active"]),
        "created_at": row["created_at"],
    }


def prepare_indicator_fields(
    *,
    name: str,
    value_text: str,
    canonical_name_override: str | None = None,
    code: str | None = None,
    category: str | None = None,
    value_num: float | None = None,
    unit: str | None = None,
    ref_low: float | None = None,
    ref_high: float | None = None,
    ref_range: str | None = None,
    status: str | None = None,
    measured_at: str | None = None,
    notes: str | None = None,
) -> dict[str, Any]:
    canonical_name, normalized_code, inferred_category = normalize_indicator_name(name, code)
    if canonical_name_override and canonical_name_override.strip():
        canonical_name = canonical_name_override.strip()
    cleaned_value_text = value_text.strip()
    resolved_num = value_num if value_num is not None else parse_numeric_value(cleaned_value_text)
    cleaned_ref_range = ref_range.strip() if ref_range and ref_range.strip() else None
    parsed_low, parsed_high = parse_reference_range(cleaned_ref_range)
    resolved_low = ref_low if ref_low is not None else parsed_low
    resolved_high = ref_high if ref_high is not None else parsed_high
    resolved_status = evaluate_indicator_status(
        resolved_num,
        cleaned_value_text,
        resolved_low,
        resolved_high,
        status,
    )
    resolved_category = (
        (category or "").strip()
        if category and category.strip() and category.strip() != "其他"
        else inferred_category
    )
    return {
        "category": resolved_category or "其他",
        "name": name.strip(),
        "canonical_name": canonical_name,
        "code": normalized_code,
        "value_num": resolved_num,
        "value_text": cleaned_value_text,
        "unit": unit.strip() if unit and unit.strip() else None,
        "ref_low": resolved_low,
        "ref_high": resolved_high,
        "ref_range": cleaned_ref_range,
        "status": resolved_status,
        "measured_at": measured_at.strip() if measured_at and measured_at.strip() else None,
        "notes": notes.strip() if notes and notes.strip() else None,
    }


def cleanup_attachments(storage: FileStorage, attachments: list[dict[str, Any]]) -> None:
    for att in attachments:
        filename = att.get("filename") or att.get("url")
        if not filename:
            continue
        try:
            storage.delete_file(str(filename))
        except Exception:
            # 附件清理失败不应阻塞主事务或掩盖删除结果
            continue


def fetch_record_detail(conn: Any, record_id: str) -> dict[str, Any]:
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


def insert_indicators(
    conn: Any,
    *,
    record_id: str,
    member_id: str,
    default_measured_at: str | None,
    items: Sequence[IndicatorInput | dict[str, Any]],
) -> None:
    for raw_item in items:
        item = (
            raw_item
            if isinstance(raw_item, IndicatorInput)
            else IndicatorInput.model_validate(raw_item)
        )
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
