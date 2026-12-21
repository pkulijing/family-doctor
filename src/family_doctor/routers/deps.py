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
    expand_and_normalize_indicator,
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
        "canonical_code": row["canonical_code"] if "canonical_code" in keys else None,
        "code": row["code"],
        "value_type": (
            row["value_type"] if "value_type" in keys and row["value_type"] else "numeric"
        ),
        "value_num": row["value_num"],
        "value_text": row["value_text"],
        "unit": row["unit"],
        "ref_low": row["ref_low"],
        "ref_high": row["ref_high"],
        "ref_range": row["ref_range"],
        "status": row["status"],
        "measured_at": row["measured_at"],
        "notes": row["notes"],
        "raw_category": row["raw_category"] if "raw_category" in keys else None,
        "raw_name": row["raw_name"] if "raw_name" in keys else None,
        "raw_value_text": row["raw_value_text"] if "raw_value_text" in keys else None,
        "raw_unit": row["raw_unit"] if "raw_unit" in keys else None,
        "raw_ref_range": row["raw_ref_range"] if "raw_ref_range" in keys else None,
        "source_group_id": row["source_group_id"] if "source_group_id" in keys else None,
        "record_type": row["record_type"] if "record_type" in keys else None,
        "record_count": (
            int(row["record_count"])
            if "record_count" in keys and row["record_count"] is not None
            else None
        ),
        "report_count": (
            int(row["report_count"])
            if "report_count" in keys and row["report_count"] is not None
            else None
        ),
        "visit_count": (
            int(row["visit_count"])
            if "visit_count" in keys and row["visit_count"] is not None
            else None
        ),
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
    gender: str | None = None,
    raw_category: str | None = None,
    raw_name: str | None = None,
    raw_value_text: str | None = None,
    raw_unit: str | None = None,
    raw_ref_range: str | None = None,
    source_group_id: str | None = None,
    allow_split: bool = True,
    prefer_raw: bool = True,
    category_override: str | None = None,
) -> dict[str, Any]:
    cleaned_value_text = value_text.strip()
    cleaned_ref_range = ref_range.strip() if ref_range and ref_range.strip() else None
    expanded = expand_and_normalize_indicator(
        name=name,
        value_text=cleaned_value_text,
        code=code,
        category=category,
        unit=unit,
        ref_range=cleaned_ref_range,
        status=status,
        notes=notes,
        gender=gender,
        raw_category=raw_category,
        raw_name=raw_name,
        raw_value_text=raw_value_text,
        raw_unit=raw_unit,
        raw_ref_range=raw_ref_range,
        source_group_id=source_group_id,
        canonical_name_override=canonical_name_override,
        allow_split=allow_split,
        prefer_raw=prefer_raw,
        category_override=category_override,
    )
    if expanded:
        first = expanded[0]
        use_converted = first.converted or len(expanded) > 1
        resolved_num = first.value_num if (use_converted or value_num is None) else value_num
        resolved_low = first.ref_low if (use_converted or ref_low is None) else ref_low
        resolved_high = first.ref_high if (use_converted or ref_high is None) else ref_high
        resolved_status = evaluate_indicator_status(
            resolved_num,
            first.value_text,
            resolved_low,
            resolved_high,
            status if (status is not None and not use_converted) else first.status,
            value_type=first.value_type,
        )
        return {
            **first.to_dict(),
            "value_num": resolved_num,
            "ref_low": resolved_low,
            "ref_high": resolved_high,
            "status": resolved_status,
            "measured_at": measured_at.strip() if measured_at and measured_at.strip() else None,
        }

    canonical_name, normalized_code, inferred_category = normalize_indicator_name(name, code)
    if canonical_name_override and canonical_name_override.strip():
        canonical_name = canonical_name_override.strip()
    resolved_num = value_num if value_num is not None else parse_numeric_value(cleaned_value_text)
    parsed_low, parsed_high = parse_reference_range(cleaned_ref_range, gender=gender)
    resolved_low = ref_low if ref_low is not None else parsed_low
    resolved_high = ref_high if ref_high is not None else parsed_high
    resolved_status = evaluate_indicator_status(
        resolved_num,
        cleaned_value_text,
        resolved_low,
        resolved_high,
        status,
    )
    return {
        "category": inferred_category or "其他",
        "name": name.strip(),
        "canonical_name": canonical_name,
        "canonical_code": None,
        "code": normalized_code,
        "value_type": "numeric" if resolved_num is not None else "text",
        "value_num": resolved_num,
        "value_text": cleaned_value_text,
        "unit": unit.strip() if unit and unit.strip() else None,
        "ref_low": resolved_low,
        "ref_high": resolved_high,
        "ref_range": cleaned_ref_range,
        "status": resolved_status,
        "measured_at": measured_at.strip() if measured_at and measured_at.strip() else None,
        "notes": notes.strip() if notes and notes.strip() else None,
        "raw_category": raw_category or category,
        "raw_name": raw_name or name.strip(),
        "raw_value_text": raw_value_text or cleaned_value_text,
        "raw_unit": raw_unit
        if raw_unit is not None
        else (unit.strip() if unit and unit.strip() else None),
        "raw_ref_range": raw_ref_range if raw_ref_range is not None else cleaned_ref_range,
        "source_group_id": source_group_id,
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
               (SELECT COUNT(*) FROM checkup_indicators i WHERE i.record_id = r.id AND i.status IN ('high', 'low', 'abnormal')) AS abnormal_count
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


def _get_member_gender(conn: Any, member_id: str) -> str | None:
    row = conn.execute("SELECT gender FROM members WHERE id = ?", (member_id,)).fetchone()
    if row is None or not row["gender"]:
        return None
    return str(row["gender"])


def insert_indicators(
    conn: Any,
    *,
    record_id: str,
    member_id: str,
    default_measured_at: str | None,
    items: Sequence[IndicatorInput | dict[str, Any]],
    member_gender: str | None = None,
    respect_category_override: bool = True,
) -> None:
    gender = member_gender if member_gender is not None else _get_member_gender(conn, member_id)
    for raw_item in items:
        item = (
            raw_item
            if isinstance(raw_item, IndicatorInput)
            else IndicatorInput.model_validate(raw_item)
        )
        # 已携带 source_group_id 的条目来自前置拆分（ai_parser / 合并 / 详情页保留旧指标），严禁再按 raw_* 二次拆分
        is_presplit = bool(item.source_group_id and item.source_group_id.strip())
        # 已换算条目若从表单回传且保留了旧 raw_*，走已规整列避免再次触发 converted=True 覆盖人工 status
        is_preconverted = bool(
            item.raw_value_text is not None
            and (
                item.raw_value_text.strip() != item.value_text.strip()
                or (item.raw_unit or "").strip().lower() != (item.unit or "").strip().lower()
            )
        )
        expanded = expand_and_normalize_indicator(
            name=item.name,
            value_text=item.value_text,
            code=item.code,
            category=item.category,
            unit=item.unit,
            ref_range=item.ref_range,
            status=item.status,
            notes=item.notes,
            gender=gender,
            raw_category=item.raw_category,
            raw_name=item.raw_name,
            raw_value_text=item.raw_value_text,
            raw_unit=item.raw_unit,
            raw_ref_range=item.raw_ref_range,
            source_group_id=item.source_group_id,
            canonical_name_override=item.canonical_name,
            allow_split=not is_presplit,
            prefer_raw=not (is_presplit or is_preconverted),
            category_override=item.category if respect_category_override else None,
        )
        measured_at = (
            item.measured_at.strip()
            if item.measured_at and item.measured_at.strip()
            else default_measured_at
        )
        for norm in expanded:
            use_converted = norm.converted or len(expanded) > 1
            resolved_num = (
                norm.value_num if (use_converted or item.value_num is None) else item.value_num
            )
            resolved_low = norm.ref_low if (use_converted or item.ref_low is None) else item.ref_low
            resolved_high = (
                norm.ref_high if (use_converted or item.ref_high is None) else item.ref_high
            )
            resolved_status = evaluate_indicator_status(
                resolved_num,
                norm.value_text,
                resolved_low,
                resolved_high,
                item.status if (item.status is not None and not use_converted) else norm.status,
                value_type=norm.value_type,
            )
            conn.execute(
                """
                INSERT INTO checkup_indicators (
                    id, record_id, member_id, category, name, canonical_name, canonical_code, code,
                    value_type, value_num, value_text, unit, ref_low, ref_high, ref_range,
                    status, measured_at, notes,
                    raw_category, raw_name, raw_value_text, raw_unit, raw_ref_range, source_group_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    uuid.uuid4().hex,
                    record_id,
                    member_id,
                    norm.category,
                    norm.name,
                    norm.canonical_name,
                    norm.canonical_code,
                    norm.code,
                    norm.value_type,
                    resolved_num,
                    norm.value_text,
                    norm.unit,
                    resolved_low,
                    resolved_high,
                    norm.ref_range,
                    resolved_status,
                    measured_at,
                    norm.notes,
                    norm.raw_category,
                    norm.raw_name,
                    norm.raw_value_text,
                    norm.raw_unit,
                    norm.raw_ref_range,
                    norm.source_group_id,
                ),
            )
