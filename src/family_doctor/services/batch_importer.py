"""批量历史单据异步 AI 导入队列与同次就诊自动合并引擎。"""

from __future__ import annotations

import asyncio
import datetime as dt
import json
import logging
import uuid
from collections.abc import Callable
from contextlib import suppress
from pathlib import Path
from typing import Any

from fastapi import HTTPException

from family_doctor.database import Database
from family_doctor.routers.deps import (
    fetch_record_detail,
    insert_indicators,
    load_json_list,
)
from family_doctor.services.ai_parser import (
    AIConfigurationError,
    AIParseError,
    ParseInputFile,
    _redact_secret,
    departments_match,
    hospitals_match,
    is_auxiliary_department,
    match_member_by_name,
    normalize_patient_gender,
    normalize_patient_name,
    normalize_visit_date,
    parse_medical_files,
)
from family_doctor.services.file_storage import FileStorage, FileValidationError
from family_doctor.services.indicator_normalizer import (
    build_indicator_dedupe_key,
    expand_and_normalize_indicator,
    is_invoice_like_indicator,
)
from family_doctor.services.settings_service import SettingsService

logger = logging.getLogger(__name__)

_VALID_RECORD_TYPES = frozenset({"report", "diagnosis", "examination", "prescription", "symptom"})
_TYPE_PRIORITY: dict[str, int] = {
    "report": 5,
    "diagnosis": 4,
    "examination": 3,
    "prescription": 2,
    "symptom": 1,
}
_TYPE_TAGS: dict[str, str] = {
    "report": "体检报告",
    "diagnosis": "诊断",
    "examination": "检查",
    "prescription": "处方",
    "symptom": "症状",
}
_INVOICE_KEYWORDS = ("发票", "票据", "收据", "收费凭证", "门诊收费")
_AUTO_MERGE_ANY_DAYS = 2
_AUTO_MERGE_RELATED_DAYS = 7


def _clean_str(val: Any) -> str | None:
    if not isinstance(val, str):
        return None
    stripped = val.strip()
    return stripped or None


def _looks_like_invoice(title: str | None, content: str | None = None) -> bool:
    haystack = f"{title or ''} {content or ''}"
    return any(kw in haystack for kw in _INVOICE_KEYWORDS)


def _is_pure_invoice_payload(
    parsed: dict[str, Any],
    incoming_title: str | None,
    incoming_indicators: list[Any],
) -> bool:
    """判定解析载荷是否为纯发票单据，避免标题含“发票/票据”的混合单据误丢临床指标。"""
    if parsed.get("is_invoice") is True:
        return True
    if not _looks_like_invoice(incoming_title):
        return False
    valid_dicts = [
        ind for ind in incoming_indicators if isinstance(ind, dict) and _clean_str(ind.get("name"))
    ]
    if not valid_dicts:
        return True
    return all(
        is_invoice_like_indicator(
            category=_clean_str(ind.get("category")),
            name=str(ind.get("name") or ""),
            unit=_clean_str(ind.get("unit")),
        )
        for ind in valid_dicts
    )


def _doc_label(doc_type: str, title: str | None, content: str | None) -> str:
    if _looks_like_invoice(title, content):
        return "发票"
    return _TYPE_TAGS.get(doc_type, "记录")


def _merge_unique_tags(existing: list[Any], incoming: list[str]) -> list[str]:
    merged: list[str] = []
    seen: set[str] = set()
    for raw in [*existing, *incoming]:
        tag = str(raw).strip()
        if not tag or tag in seen:
            continue
        seen.add(tag)
        merged.append(tag)
    return merged


def _merge_text_block(
    existing: str | None,
    incoming: str | None,
    *,
    label: str,
    multiline: bool,
) -> str | None:
    old = _clean_str(existing)
    new = _clean_str(incoming)
    if not new:
        return old
    if not old:
        return new
    if new in old:
        return old
    if multiline:
        return f"{old}\n\n【{label}】\n{new}"
    return f"{old}\n[{label}] {new}"


def _load_json_dict(raw: str | None) -> dict[str, Any]:
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _parse_iso_date(raw: str | None) -> dt.date | None:
    normalized = normalize_visit_date(raw)
    if not normalized:
        return None
    try:
        return dt.date.fromisoformat(normalized)
    except ValueError:
        return None


def _pick_merged_department(existing_dept: str | None, incoming_dept: str | None) -> str | None:
    old_dept = _clean_str(existing_dept)
    new_dept = _clean_str(incoming_dept)
    if not new_dept:
        return old_dept
    if not old_dept:
        return new_dept
    if is_auxiliary_department(old_dept) and not is_auxiliary_department(new_dept):
        return new_dept
    return old_dept


def _merge_attachments_unique(
    existing: list[Any], incoming: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    merged: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    seen_files: set[str] = set()
    for raw in [*existing, *incoming]:
        if not isinstance(raw, dict):
            continue
        att_id = _clean_str(raw.get("id"))
        filename = _clean_str(raw.get("filename"))
        if (att_id and att_id in seen_ids) or (filename and filename in seen_files):
            continue
        if att_id:
            seen_ids.add(att_id)
        if filename:
            seen_files.add(filename)
        merged.append(raw)
    return merged


def _find_auto_merge_target(
    conn: Any,
    *,
    member_id: str,
    incoming_date: str,
    incoming_hospital: str,
    incoming_department: str | None,
    doc_type: str,
    incoming_title: str | None,
    incoming_content: str | None,
) -> Any | None:
    in_date = _parse_iso_date(incoming_date)
    if in_date is None:
        return None
    min_date = (in_date - dt.timedelta(days=_AUTO_MERGE_RELATED_DAYS)).isoformat()
    max_date = (in_date + dt.timedelta(days=_AUTO_MERGE_RELATED_DAYS)).isoformat()
    candidates = conn.execute(
        """
        SELECT * FROM medical_records
        WHERE member_id = ? AND visit_date BETWEEN ? AND ?
        ORDER BY created_at ASC
        """,
        (member_id, min_date, max_date),
    ).fetchall()

    in_is_aux_doc = doc_type == "examination" or _looks_like_invoice(
        incoming_title, incoming_content
    )
    in_dept_is_aux_or_empty = not _clean_str(incoming_department) or is_auxiliary_department(
        incoming_department
    )

    scored: list[tuple[tuple[int, int, str, str], Any]] = []
    for row in candidates:
        if not hospitals_match(row["hospital"], incoming_hospital):
            continue
        cand_date = _parse_iso_date(_clean_str(row["visit_date"]))
        if cand_date is None:
            continue
        delta = abs((in_date - cand_date).days)
        cand_type = str(row["type"])
        cand_dept = _clean_str(row["department"])
        dept_matched = departments_match(cand_dept, incoming_department)

        if delta <= _AUTO_MERGE_ANY_DAYS:
            allow = True
        elif delta <= _AUTO_MERGE_RELATED_DAYS:
            if cand_type == "report" and doc_type == "report":
                allow = False
            elif dept_matched:
                allow = True
            else:
                cand_is_aux_doc = cand_type == "examination" or _looks_like_invoice(
                    _clean_str(row["title"]), _clean_str(row["content"])
                )
                cand_dept_is_aux_or_empty = not cand_dept or is_auxiliary_department(cand_dept)
                allow = (in_is_aux_doc and in_dept_is_aux_or_empty) or (
                    cand_is_aux_doc and cand_dept_is_aux_or_empty
                )
        else:
            allow = False

        if allow:
            sort_key = (delta, 0 if dept_matched else 1, str(row["created_at"]), str(row["id"]))
            scored.append((sort_key, row))

    if not scored:
        return None
    scored.sort(key=lambda item: item[0])
    return scored[0][1]


def _merge_indicators_into_record(
    conn: Any,
    *,
    target_record_id: str,
    member_id: str,
    default_measured_at: str | None,
    incoming_indicators: list[Any],
    is_invoice_doc: bool = False,
) -> None:
    if not incoming_indicators or is_invoice_doc:
        return
    m_row = conn.execute("SELECT gender FROM members WHERE id = ?", (member_id,)).fetchone()
    member_gender = str(m_row["gender"]) if (m_row and m_row["gender"]) else None
    existing_ind_rows = conn.execute(
        "SELECT canonical_name, value_num, value_text, unit FROM checkup_indicators WHERE record_id = ?",
        (target_record_id,),
    ).fetchall()
    seen_keys: set[tuple[str, str, str]] = {
        build_indicator_dedupe_key(
            str(r["canonical_name"]),
            r["value_num"],
            str(r["value_text"] or ""),
            r["unit"],
        )
        for r in existing_ind_rows
    }

    new_items: list[dict[str, Any]] = []
    for raw_ind in incoming_indicators:
        if not isinstance(raw_ind, dict) or not _clean_str(raw_ind.get("name")):
            continue
        if is_invoice_like_indicator(
            category=_clean_str(raw_ind.get("category")),
            name=str(raw_ind.get("name") or ""),
            unit=_clean_str(raw_ind.get("unit")),
        ):
            continue
        src_group_id = _clean_str(raw_ind.get("source_group_id"))
        is_presplit = bool(src_group_id)
        expanded = expand_and_normalize_indicator(
            name=str(raw_ind.get("name") or ""),
            value_text=str(raw_ind.get("value_text") or ""),
            code=_clean_str(raw_ind.get("code")),
            category=_clean_str(raw_ind.get("category")),
            unit=_clean_str(raw_ind.get("unit")),
            ref_range=_clean_str(raw_ind.get("ref_range")),
            status=_clean_str(raw_ind.get("status")),
            notes=_clean_str(raw_ind.get("notes")),
            gender=member_gender,
            raw_category=_clean_str(raw_ind.get("raw_category")),
            raw_name=_clean_str(raw_ind.get("raw_name")),
            raw_value_text=_clean_str(raw_ind.get("raw_value_text")),
            raw_unit=_clean_str(raw_ind.get("raw_unit")),
            raw_ref_range=_clean_str(raw_ind.get("raw_ref_range")),
            source_group_id=src_group_id,
            canonical_name_override=_clean_str(raw_ind.get("canonical_name")),
            allow_split=not is_presplit,
            prefer_raw=not is_presplit,
        )
        for item in expanded:
            dedupe_key = build_indicator_dedupe_key(
                item.canonical_name,
                item.value_num,
                item.value_text,
                item.unit,
            )
            if dedupe_key in seen_keys:
                continue
            seen_keys.add(dedupe_key)
            item_dict = item.to_dict()
            item_dict["measured_at"] = _clean_str(raw_ind.get("measured_at")) or default_measured_at
            new_items.append(item_dict)
    if new_items:
        insert_indicators(
            conn,
            record_id=target_record_id,
            member_id=member_id,
            default_measured_at=default_measured_at,
            items=new_items,
            member_gender=member_gender,
            respect_category_override=False,
        )


def persist_parsed_record(
    conn: Any,
    *,
    member_id: str,
    parsed: dict[str, Any],
    attachments: list[dict[str, Any]],
    fallback_title: str | None,
    merge_same_visit: bool = True,
    default_type: str = "report",
) -> tuple[dict[str, Any], bool]:
    """在当前 BEGIN IMMEDIATE 事务内入库解析结果，支持同人+同日+同医院跨类型合并。"""
    raw_type = _clean_str(parsed.get("type"))
    doc_type = (
        raw_type
        if raw_type in _VALID_RECORD_TYPES
        else (default_type if default_type in _VALID_RECORD_TYPES else "report")
    )
    incoming_title = _clean_str(parsed.get("title")) or _clean_str(fallback_title)
    incoming_hospital = _clean_str(parsed.get("hospital"))
    incoming_department = _clean_str(parsed.get("department"))
    incoming_doctor = _clean_str(parsed.get("doctor"))
    incoming_date = normalize_visit_date(_clean_str(parsed.get("visit_date")))
    incoming_summary = _clean_str(parsed.get("ai_summary"))
    incoming_content = _clean_str(parsed.get("content"))
    incoming_ocr = _clean_str(parsed.get("ocr_raw"))
    incoming_indicators = (
        parsed.get("indicators") if isinstance(parsed.get("indicators"), list) else []
    )

    doc_tag = _doc_label(doc_type, incoming_title, incoming_content)
    doc_tags = [doc_tag] if doc_tag else []

    existing_row = None
    if merge_same_visit and incoming_date and incoming_hospital:
        existing_row = _find_auto_merge_target(
            conn,
            member_id=member_id,
            incoming_date=incoming_date,
            incoming_hospital=incoming_hospital,
            incoming_department=incoming_department,
            doc_type=doc_type,
            incoming_title=incoming_title,
            incoming_content=incoming_content,
        )

    if existing_row is not None:
        record_id = str(existing_row["id"])
        old_type = str(existing_row["type"])
        old_priority = _TYPE_PRIORITY.get(old_type, 0)
        new_priority = _TYPE_PRIORITY.get(doc_type, 0)
        final_type = doc_type if new_priority > old_priority else old_type

        old_title = _clean_str(existing_row["title"])
        if not old_title or (
            _looks_like_invoice(old_title)
            and not _looks_like_invoice(incoming_title)
            and new_priority >= old_priority
            and incoming_title
        ):
            final_title = incoming_title
        else:
            final_title = old_title

        old_date = normalize_visit_date(_clean_str(existing_row["visit_date"]))
        if old_date and incoming_date:
            final_visit_date = min(old_date, incoming_date)
        else:
            final_visit_date = old_date or incoming_date

        label = (
            f"{incoming_date} {doc_tag}"
            if (old_date and incoming_date and incoming_date != old_date)
            else doc_tag
        )
        final_department = _pick_merged_department(existing_row["department"], incoming_department)
        final_doctor = _clean_str(existing_row["doctor"]) or incoming_doctor
        final_summary = _merge_text_block(
            existing_row["ai_summary"],
            incoming_summary,
            label=label,
            multiline=False,
        )
        final_content = _merge_text_block(
            existing_row["content"],
            incoming_content,
            label=label,
            multiline=True,
        )
        old_ocr = _clean_str(existing_row["ocr_raw"])
        if old_ocr and incoming_ocr:
            final_ocr = f"{old_ocr}\n\n---\n\n{incoming_ocr}"
        else:
            final_ocr = old_ocr or incoming_ocr

        old_attachments = load_json_list(existing_row["attachments"])
        merged_attachments = _merge_attachments_unique(old_attachments, attachments)
        old_tags = load_json_list(existing_row["tags"])
        # 旧记录可能尚未带上文档类型标签，合并时补齐两侧标签便于筛选识别
        old_tag = _doc_label(old_type, old_title, _clean_str(existing_row["content"]))
        merged_tags = _merge_unique_tags(old_tags, [old_tag, *doc_tags])

        conn.execute(
            """
            UPDATE medical_records
            SET type = ?, title = ?, visit_date = ?, department = ?, doctor = ?,
                content = ?, ai_summary = ?, ocr_raw = ?,
                attachments = ?, tags = ?, updated_at = datetime('now', 'localtime')
            WHERE id = ?
            """,
            (
                final_type,
                final_title,
                final_visit_date,
                final_department,
                final_doctor,
                final_content,
                final_summary,
                final_ocr,
                json.dumps(merged_attachments, ensure_ascii=False),
                json.dumps(merged_tags, ensure_ascii=False),
                record_id,
            ),
        )

        _merge_indicators_into_record(
            conn,
            target_record_id=record_id,
            member_id=member_id,
            default_measured_at=incoming_date or final_visit_date,
            incoming_indicators=incoming_indicators,
            is_invoice_doc=_is_pure_invoice_payload(parsed, incoming_title, incoming_indicators),
        )

        return fetch_record_detail(conn, record_id), True

    record_id = uuid.uuid4().hex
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
            doc_type,
            incoming_title,
            incoming_hospital,
            incoming_department,
            incoming_doctor,
            incoming_date,
            incoming_content,
            incoming_summary,
            incoming_ocr,
            json.dumps(attachments, ensure_ascii=False),
            json.dumps(doc_tags, ensure_ascii=False),
        ),
    )
    if not _is_pure_invoice_payload(parsed, incoming_title, incoming_indicators):
        filtered_incoming = [
            ind
            for ind in incoming_indicators
            if not (
                isinstance(ind, dict)
                and is_invoice_like_indicator(
                    category=_clean_str(ind.get("category")),
                    name=str(ind.get("name") or ""),
                    unit=_clean_str(ind.get("unit")),
                )
            )
        ]
        if filtered_incoming:
            insert_indicators(
                conn,
                record_id=record_id,
                member_id=member_id,
                default_measured_at=incoming_date,
                items=filtered_incoming,
                respect_category_override=False,
            )
    return fetch_record_detail(conn, record_id), False


def merge_records_in_tx(
    conn: Any,
    *,
    target_record_id: str,
    source_record_ids: list[str],
    title_override: str | None = None,
) -> dict[str, Any]:
    """在 BEGIN IMMEDIATE 事务内手动合并多条同成员记录到目标记录，保留全部物理附件。"""
    target_row = conn.execute(
        "SELECT * FROM medical_records WHERE id = ?",
        (target_record_id,),
    ).fetchone()
    if target_row is None:
        raise HTTPException(status_code=404, detail="目标医疗记录不存在")

    deduped_source_ids: list[str] = []
    seen_source: set[str] = set()
    for sid in source_record_ids:
        clean_id = sid.strip()
        if not clean_id or clean_id == target_record_id or clean_id in seen_source:
            continue
        seen_source.add(clean_id)
        deduped_source_ids.append(clean_id)

    if not deduped_source_ids:
        raise HTTPException(status_code=400, detail="请至少选择一条要合并的源记录")

    placeholders = ",".join("?" for _ in deduped_source_ids)
    source_rows = conn.execute(
        f"SELECT * FROM medical_records WHERE id IN ({placeholders})",
        deduped_source_ids,
    ).fetchall()
    if len(source_rows) != len(deduped_source_ids):
        raise HTTPException(status_code=404, detail="部分待合并的源记录不存在")

    member_id = str(target_row["member_id"])
    for row in source_rows:
        if str(row["member_id"]) != member_id:
            raise HTTPException(status_code=400, detail="只能合并同一位家庭成员的记录")

    ordered_sources = sorted(
        source_rows,
        key=lambda r: (
            normalize_visit_date(_clean_str(r["visit_date"])) or "9999-99-99",
            str(r["created_at"]),
            str(r["id"]),
        ),
    )

    final_type = str(target_row["type"])
    final_title = _clean_str(target_row["title"])
    final_visit_date = normalize_visit_date(_clean_str(target_row["visit_date"]))
    final_hospital = _clean_str(target_row["hospital"])
    final_department = _clean_str(target_row["department"])
    final_doctor = _clean_str(target_row["doctor"])
    final_summary = _clean_str(target_row["ai_summary"])
    final_content = _clean_str(target_row["content"])
    final_ocr = _clean_str(target_row["ocr_raw"])
    merged_attachments = _merge_attachments_unique(load_json_list(target_row["attachments"]), [])
    target_tag = _doc_label(final_type, final_title, final_content)
    merged_tags = _merge_unique_tags(load_json_list(target_row["tags"]), [target_tag])

    existing_ind_rows = conn.execute(
        "SELECT canonical_name, value_num, value_text, unit FROM checkup_indicators WHERE record_id = ?",
        (target_record_id,),
    ).fetchall()
    seen_ind_keys = {
        build_indicator_dedupe_key(
            str(r["canonical_name"]),
            r["value_num"],
            str(r["value_text"] or ""),
            r["unit"],
        )
        for r in existing_ind_rows
    }

    for src in ordered_sources:
        src_id = str(src["id"])
        src_type = str(src["type"])
        src_title = _clean_str(src["title"])
        src_date = normalize_visit_date(_clean_str(src["visit_date"]))
        src_content = _clean_str(src["content"])
        src_tag = _doc_label(src_type, src_title, src_content)
        old_priority = _TYPE_PRIORITY.get(final_type, 0)
        new_priority = _TYPE_PRIORITY.get(src_type, 0)

        if new_priority > old_priority:
            final_type = src_type
        if not final_title or (
            _looks_like_invoice(final_title)
            and not _looks_like_invoice(src_title)
            and new_priority >= old_priority
            and src_title
        ):
            final_title = src_title

        label = (
            f"{src_date} {src_tag}"
            if (final_visit_date and src_date and src_date != final_visit_date)
            else src_tag
        )
        if final_visit_date and src_date:
            final_visit_date = min(final_visit_date, src_date)
        else:
            final_visit_date = final_visit_date or src_date

        final_hospital = final_hospital or _clean_str(src["hospital"])
        final_department = _pick_merged_department(final_department, src["department"])
        final_doctor = final_doctor or _clean_str(src["doctor"])
        final_summary = _merge_text_block(
            final_summary,
            src["ai_summary"],
            label=label,
            multiline=False,
        )
        final_content = _merge_text_block(
            final_content,
            src_content,
            label=label,
            multiline=True,
        )
        src_ocr = _clean_str(src["ocr_raw"])
        if final_ocr and src_ocr:
            final_ocr = f"{final_ocr}\n\n---\n\n{src_ocr}"
        else:
            final_ocr = final_ocr or src_ocr

        merged_attachments = _merge_attachments_unique(
            merged_attachments, load_json_list(src["attachments"])
        )
        merged_tags = _merge_unique_tags(merged_tags, [*load_json_list(src["tags"]), src_tag])

        # 迁移不重复指标到目标记录，重复项由随后删除源记录级联清理
        src_inds = conn.execute(
            "SELECT id, canonical_name, value_num, value_text, unit FROM checkup_indicators WHERE record_id = ?",
            (src_id,),
        ).fetchall()
        for ind in src_inds:
            dedupe_key = build_indicator_dedupe_key(
                str(ind["canonical_name"]),
                ind["value_num"],
                str(ind["value_text"] or ""),
                ind["unit"],
            )
            if dedupe_key in seen_ind_keys:
                continue
            seen_ind_keys.add(dedupe_key)
            conn.execute(
                "UPDATE checkup_indicators SET record_id = ?, member_id = ? WHERE id = ?",
                (target_record_id, member_id, str(ind["id"])),
            )

        conn.execute(
            "UPDATE medications SET record_id = ?, member_id = ? WHERE record_id = ?",
            (target_record_id, member_id, src_id),
        )
        conn.execute(
            "UPDATE import_tasks SET record_id = ?, merged_into_existing = 1 WHERE record_id = ?",
            (target_record_id, src_id),
        )

    cleaned_override = _clean_str(title_override)
    if cleaned_override:
        final_title = cleaned_override

    conn.execute(
        """
        UPDATE medical_records
        SET type = ?, title = ?, visit_date = ?, hospital = ?, department = ?, doctor = ?,
            content = ?, ai_summary = ?, ocr_raw = ?,
            attachments = ?, tags = ?, updated_at = datetime('now', 'localtime')
        WHERE id = ?
        """,
        (
            final_type,
            final_title,
            final_visit_date,
            final_hospital,
            final_department,
            final_doctor,
            final_content,
            final_summary,
            final_ocr,
            json.dumps(merged_attachments, ensure_ascii=False),
            json.dumps(merged_tags, ensure_ascii=False),
            target_record_id,
        ),
    )
    # 仅删除源记录行，物理附件文件已迁入目标记录 attachments，绝不可调用 cleanup_attachments
    conn.execute(
        f"DELETE FROM medical_records WHERE id IN ({placeholders})",
        deduped_source_ids,
    )
    return fetch_record_detail(conn, target_record_id)


def recompute_batch_status(conn: Any, batch_id: str) -> str:
    row = conn.execute(
        """
        SELECT
            COUNT(*) AS total_count,
            SUM(CASE WHEN status = 'pending' THEN 1 ELSE 0 END) AS pending_count,
            SUM(CASE WHEN status = 'processing' THEN 1 ELSE 0 END) AS processing_count
        FROM import_tasks
        WHERE batch_id = ?
        """,
        (batch_id,),
    ).fetchone()
    total_count = int(row["total_count"] or 0) if row else 0
    pending_count = int(row["pending_count"] or 0) if row else 0
    processing_count = int(row["processing_count"] or 0) if row else 0

    if processing_count > 0:
        status = "processing"
    elif pending_count > 0:
        status = "queued"
    else:
        status = "completed"

    conn.execute(
        """
        UPDATE import_batches
        SET status = ?, total_count = ?, updated_at = datetime('now', 'localtime')
        WHERE id = ?
        """,
        (status, total_count, batch_id),
    )
    return status


def serialize_task_row(row: Any) -> dict[str, Any]:
    parsed = _load_json_dict(row["parsed_json"])
    attachment = _load_json_dict(row["attachment_json"])
    warnings = [str(w) for w in load_json_list(row["warnings_json"])]
    indicators = parsed.get("indicators") if isinstance(parsed.get("indicators"), list) else []
    raw_type = _clean_str(parsed.get("type"))
    record_type = raw_type if raw_type in _VALID_RECORD_TYPES else _clean_str(row["record_type"])
    if record_type not in _VALID_RECORD_TYPES:
        record_type = None
    patient_gender = normalize_patient_gender(
        _clean_str(row["patient_gender"]) or _clean_str(parsed.get("patient_gender"))
    )
    return {
        "id": str(row["id"]),
        "batch_id": str(row["batch_id"]),
        "original_name": str(row["original_name"]),
        "attachment": attachment,
        "status": str(row["status"]),
        "record_id": _clean_str(row["record_id"]),
        "record_title": _clean_str(row["record_title"]) or _clean_str(parsed.get("title")),
        "member_id": _clean_str(row["record_member_id"]),
        "member_name": _clean_str(row["record_member_name"]),
        "visit_date": _clean_str(row["record_visit_date"])
        or normalize_visit_date(_clean_str(parsed.get("visit_date"))),
        "hospital": _clean_str(row["record_hospital"]) or _clean_str(parsed.get("hospital")),
        "record_type": record_type,
        "indicator_count": len(indicators),
        "merged_into_existing": bool(row["merged_into_existing"]),
        "member_action": _clean_str(row["member_action"]),
        "patient_name": _clean_str(row["patient_name"])
        or normalize_patient_name(_clean_str(parsed.get("patient_name"))),
        "patient_gender": patient_gender,
        "ai_summary": _clean_str(parsed.get("ai_summary")),
        "warnings": warnings,
        "error_message": _clean_str(row["error_message"]),
        "created_at": str(row["created_at"]),
        "updated_at": str(row["updated_at"]),
    }


def _fetch_batch_summary_row(conn: Any, batch_id: str) -> dict[str, Any] | None:
    row = conn.execute(
        """
        SELECT
            b.*,
            m.name AS explicit_member_name,
            (SELECT COUNT(*) FROM import_tasks t WHERE t.batch_id = b.id) AS total_count_live,
            (SELECT COUNT(*) FROM import_tasks t WHERE t.batch_id = b.id AND t.status = 'pending') AS pending_count,
            (SELECT COUNT(*) FROM import_tasks t WHERE t.batch_id = b.id AND t.status = 'processing') AS processing_count,
            (SELECT COUNT(*) FROM import_tasks t WHERE t.batch_id = b.id AND t.status = 'completed') AS completed_count,
            (SELECT COUNT(*) FROM import_tasks t WHERE t.batch_id = b.id AND t.status = 'needs_member') AS needs_member_count,
            (SELECT COUNT(*) FROM import_tasks t WHERE t.batch_id = b.id AND t.status = 'failed') AS failed_count,
            (SELECT COUNT(*) FROM import_tasks t WHERE t.batch_id = b.id AND t.merged_into_existing = 1) AS merged_count
        FROM import_batches b
        LEFT JOIN members m ON m.id = b.explicit_member_id
        WHERE b.id = ?
        """,
        (batch_id,),
    ).fetchone()
    if row is None:
        return None
    return _serialize_batch_summary(row)


def _serialize_batch_summary(row: Any) -> dict[str, Any]:
    return {
        "id": str(row["id"]),
        "status": str(row["status"]),
        "merge_same_visit": bool(row["merge_same_visit"]),
        "explicit_member_id": _clean_str(row["explicit_member_id"]),
        "explicit_member_name": _clean_str(row["explicit_member_name"]),
        "total_count": int(row["total_count_live"] or 0),
        "pending_count": int(row["pending_count"] or 0),
        "processing_count": int(row["processing_count"] or 0),
        "completed_count": int(row["completed_count"] or 0),
        "needs_member_count": int(row["needs_member_count"] or 0),
        "failed_count": int(row["failed_count"] or 0),
        "merged_count": int(row["merged_count"] or 0),
        "created_at": str(row["created_at"]),
        "updated_at": str(row["updated_at"]),
    }


def fetch_batch_summary(conn: Any, batch_id: str) -> dict[str, Any]:
    summary = _fetch_batch_summary_row(conn, batch_id)
    if summary is None:
        raise HTTPException(status_code=404, detail="批量导入批次不存在")
    return summary


def list_batch_summaries(conn: Any, limit: int = 20) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT
            b.*,
            m.name AS explicit_member_name,
            (SELECT COUNT(*) FROM import_tasks t WHERE t.batch_id = b.id) AS total_count_live,
            (SELECT COUNT(*) FROM import_tasks t WHERE t.batch_id = b.id AND t.status = 'pending') AS pending_count,
            (SELECT COUNT(*) FROM import_tasks t WHERE t.batch_id = b.id AND t.status = 'processing') AS processing_count,
            (SELECT COUNT(*) FROM import_tasks t WHERE t.batch_id = b.id AND t.status = 'completed') AS completed_count,
            (SELECT COUNT(*) FROM import_tasks t WHERE t.batch_id = b.id AND t.status = 'needs_member') AS needs_member_count,
            (SELECT COUNT(*) FROM import_tasks t WHERE t.batch_id = b.id AND t.status = 'failed') AS failed_count,
            (SELECT COUNT(*) FROM import_tasks t WHERE t.batch_id = b.id AND t.merged_into_existing = 1) AS merged_count
        FROM import_batches b
        LEFT JOIN members m ON m.id = b.explicit_member_id
        ORDER BY b.created_at DESC, b.rowid DESC
        LIMIT ?
        """,
        (limit,),
    ).fetchall()
    return [_serialize_batch_summary(r) for r in rows]


def fetch_batch_detail(conn: Any, batch_id: str) -> dict[str, Any]:
    summary = fetch_batch_summary(conn, batch_id)
    task_rows = conn.execute(
        """
        SELECT
            t.*,
            r.title AS record_title,
            r.type AS record_type,
            r.visit_date AS record_visit_date,
            r.hospital AS record_hospital,
            r.member_id AS record_member_id,
            m.name AS record_member_name
        FROM import_tasks t
        LEFT JOIN medical_records r ON r.id = t.record_id
        LEFT JOIN members m ON m.id = r.member_id
        WHERE t.batch_id = ?
        ORDER BY t.created_at ASC, t.rowid ASC
        """,
        (batch_id,),
    ).fetchall()
    summary["tasks"] = [serialize_task_row(r) for r in task_rows]
    return summary


def assign_task_member_in_tx(
    conn: Any,
    *,
    batch_id: str,
    task_id: str,
    member_id: str | None = None,
    new_member_name: str | None = None,
    new_member_gender: str | None = None,
    apply_to_same_name: bool = False,
) -> tuple[int, dict[str, Any]]:
    """在 BEGIN IMMEDIATE 事务内指派或新建成员，并将待指派任务（及可选同名项）归档入库/合并。"""
    batch_row = conn.execute(
        "SELECT id, merge_same_visit FROM import_batches WHERE id = ?",
        (batch_id,),
    ).fetchone()
    if batch_row is None:
        raise HTTPException(status_code=404, detail="批量导入批次不存在")

    task_row = conn.execute(
        "SELECT * FROM import_tasks WHERE id = ? AND batch_id = ?",
        (task_id, batch_id),
    ).fetchone()
    if task_row is None:
        raise HTTPException(status_code=404, detail="导入任务不存在")
    if str(task_row["status"]) != "needs_member":
        raise HTTPException(status_code=400, detail="当前任务不处于待指派成员状态")

    explicit_id = _clean_str(member_id)
    create_name = normalize_patient_name(new_member_name) if new_member_name else None
    if explicit_id and create_name:
        raise HTTPException(status_code=400, detail="请勿同时指定已有成员与新建成员姓名")
    if not explicit_id and not create_name:
        raise HTTPException(status_code=400, detail="请选择已有成员或输入新成员姓名")

    if explicit_id:
        member_row = conn.execute(
            "SELECT id, name FROM members WHERE id = ?",
            (explicit_id,),
        ).fetchone()
        if member_row is None:
            raise HTTPException(status_code=404, detail="指定的家庭成员不存在")
        target_member_id = str(member_row["id"])
        member_action = "specified"
    else:
        assert create_name is not None
        existing_members = conn.execute(
            "SELECT id, name FROM members ORDER BY created_at ASC"
        ).fetchall()
        matched = match_member_by_name(existing_members, create_name)
        if matched is not None:
            target_member_id = str(matched["id"])
            member_action = "matched"
        else:
            target_member_id = uuid.uuid4().hex
            gender = normalize_patient_gender(new_member_gender) or normalize_patient_gender(
                _clean_str(task_row["patient_gender"])
            )
            conn.execute(
                "INSERT INTO members (id, name, gender) VALUES (?, ?, ?)",
                (target_member_id, create_name, gender),
            )
            member_action = "created"

    tasks_to_assign = [task_row]
    anchor_name = normalize_patient_name(_clean_str(task_row["patient_name"]))
    if apply_to_same_name and anchor_name:
        anchor_key = "".join(anchor_name.split()).casefold()
        candidates = conn.execute(
            """
            SELECT * FROM import_tasks
            WHERE batch_id = ? AND status = 'needs_member' AND id != ?
            ORDER BY created_at ASC, rowid ASC
            """,
            (batch_id, task_id),
        ).fetchall()
        for cand in candidates:
            cand_name = normalize_patient_name(_clean_str(cand["patient_name"]))
            if cand_name and "".join(cand_name.split()).casefold() == anchor_key:
                tasks_to_assign.append(cand)

    merge_same_visit = bool(batch_row["merge_same_visit"])
    assigned_count = 0
    for row in tasks_to_assign:
        parsed = _load_json_dict(row["parsed_json"])
        attachment = _load_json_dict(row["attachment_json"])
        fallback_title = Path(str(row["original_name"])).stem.strip() or None
        record_detail, merged = persist_parsed_record(
            conn,
            member_id=target_member_id,
            parsed=parsed,
            attachments=[attachment] if attachment else [],
            fallback_title=fallback_title,
            merge_same_visit=merge_same_visit,
            default_type="report",
        )
        conn.execute(
            """
            UPDATE import_tasks
            SET status = 'completed',
                record_id = ?,
                merged_into_existing = ?,
                member_action = ?,
                error_message = NULL,
                updated_at = datetime('now', 'localtime')
            WHERE id = ?
            """,
            (record_detail["id"], 1 if merged else 0, member_action, str(row["id"])),
        )
        assigned_count += 1

    recompute_batch_status(conn, batch_id)
    return assigned_count, fetch_batch_detail(conn, batch_id)


class BatchImportWorker:
    """持久化后台异步 Worker，并发处理批量 AI 识别任务并支持重启续跑。"""

    def __init__(
        self,
        db: Database,
        storage: FileStorage,
        settings_service: SettingsService,
        *,
        ai_client_factory: Callable[..., Any] | None = None,
        max_concurrency: int = 2,
    ) -> None:
        self._db = db
        self._storage = storage
        self._settings_service = settings_service
        self._ai_client_factory = ai_client_factory
        self._max_concurrency = max(1, max_concurrency)
        self._stop_event: asyncio.Event | None = None
        self._wakeup_event: asyncio.Event | None = None
        self._dispatcher_task: asyncio.Task[None] | None = None
        self._active_tasks: set[asyncio.Task[None]] = set()
        self._semaphore: asyncio.Semaphore | None = None
        self._running = False

    def _reset_stuck_processing(self) -> int:
        with self._db.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            batch_rows = conn.execute(
                "SELECT DISTINCT batch_id FROM import_tasks WHERE status = 'processing'"
            ).fetchall()
            conn.execute(
                """
                UPDATE import_tasks
                SET status = 'pending', updated_at = datetime('now', 'localtime')
                WHERE status = 'processing'
                """
            )
            for row in batch_rows:
                recompute_batch_status(conn, str(row["batch_id"]))
            pending_cnt = int(
                conn.execute(
                    "SELECT COUNT(*) FROM import_tasks WHERE status = 'pending'"
                ).fetchone()[0]
            )
            conn.commit()
            return pending_cnt

    async def start(self) -> None:
        if self._running:
            return
        self._stop_event = asyncio.Event()
        self._wakeup_event = asyncio.Event()
        self._semaphore = asyncio.Semaphore(self._max_concurrency)
        self._running = True
        pending_cnt = await asyncio.to_thread(self._reset_stuck_processing)
        self._dispatcher_task = asyncio.create_task(
            self._dispatch_loop(), name="batch-import-dispatcher"
        )
        if pending_cnt > 0:
            self.notify()

    async def stop(self) -> None:
        if not self._running:
            return
        self._running = False
        if self._stop_event is not None:
            self._stop_event.set()
        if self._wakeup_event is not None:
            self._wakeup_event.set()
        if self._dispatcher_task is not None:
            self._dispatcher_task.cancel()
            with suppress(asyncio.CancelledError):
                await self._dispatcher_task
            self._dispatcher_task = None
        active = list(self._active_tasks)
        for task in active:
            task.cancel()
        if active:
            await asyncio.gather(*active, return_exceptions=True)
        self._active_tasks.clear()
        with suppress(Exception):
            await asyncio.to_thread(self._reset_stuck_processing)

    def notify(self) -> None:
        if self._wakeup_event is not None:
            self._wakeup_event.set()

    def _claim_next_task(self) -> dict[str, Any] | None:
        with self._db.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                """
                SELECT t.*, b.merge_same_visit, b.explicit_member_id
                FROM import_tasks t
                JOIN import_batches b ON b.id = t.batch_id
                WHERE t.status = 'pending'
                ORDER BY t.created_at ASC, t.rowid ASC
                LIMIT 1
                """
            ).fetchone()
            if row is None:
                conn.commit()
                return None
            task_id = str(row["id"])
            batch_id = str(row["batch_id"])
            conn.execute(
                """
                UPDATE import_tasks
                SET status = 'processing', error_message = NULL, updated_at = datetime('now', 'localtime')
                WHERE id = ?
                """,
                (task_id,),
            )
            recompute_batch_status(conn, batch_id)
            conn.commit()
            return dict(row)

    def _finish_task_error(self, task_id: str, batch_id: str, message: str) -> None:
        with self._db.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT id FROM import_tasks WHERE id = ?",
                (task_id,),
            ).fetchone()
            if row is not None:
                conn.execute(
                    """
                    UPDATE import_tasks
                    SET status = 'failed',
                        error_message = ?,
                        updated_at = datetime('now', 'localtime')
                    WHERE id = ?
                    """,
                    (message[:500], task_id),
                )
                recompute_batch_status(conn, batch_id)
            conn.commit()

    def _finish_task_parsed(
        self,
        *,
        task_id: str,
        batch_id: str,
        original_name: str,
        attachment: dict[str, Any],
        merge_same_visit: bool,
        explicit_member_id: str | None,
        parsed: dict[str, Any],
        warnings: list[str],
    ) -> None:
        patient_name = normalize_patient_name(_clean_str(parsed.get("patient_name")))
        patient_gender = normalize_patient_gender(_clean_str(parsed.get("patient_gender")))
        parsed["patient_name"] = patient_name
        parsed["patient_gender"] = patient_gender

        with self._db.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            exists = conn.execute(
                "SELECT id FROM import_tasks WHERE id = ?",
                (task_id,),
            ).fetchone()
            if exists is None:
                conn.commit()
                return

            target_member_id: str | None = None
            member_action: str | None = None

            if explicit_member_id:
                m_row = conn.execute(
                    "SELECT id FROM members WHERE id = ?",
                    (explicit_member_id,),
                ).fetchone()
                if m_row is not None:
                    target_member_id = str(m_row["id"])
                    member_action = "specified"

            if target_member_id is None and patient_name:
                member_rows = conn.execute(
                    "SELECT id, name FROM members ORDER BY created_at ASC"
                ).fetchall()
                matched = match_member_by_name(member_rows, patient_name)
                if matched is not None:
                    target_member_id = str(matched["id"])
                    member_action = "matched"

            if target_member_id is None:
                conn.execute(
                    """
                    UPDATE import_tasks
                    SET status = 'needs_member',
                        member_action = 'needs_selection',
                        patient_name = ?,
                        patient_gender = ?,
                        parsed_json = ?,
                        warnings_json = ?,
                        error_message = NULL,
                        updated_at = datetime('now', 'localtime')
                    WHERE id = ?
                    """,
                    (
                        patient_name,
                        patient_gender,
                        json.dumps(parsed, ensure_ascii=False),
                        json.dumps(warnings, ensure_ascii=False),
                        task_id,
                    ),
                )
            else:
                fallback_title = Path(original_name).stem.strip() or None
                record_detail, merged = persist_parsed_record(
                    conn,
                    member_id=target_member_id,
                    parsed=parsed,
                    attachments=[attachment] if attachment else [],
                    fallback_title=fallback_title,
                    merge_same_visit=merge_same_visit,
                    default_type="report",
                )
                conn.execute(
                    """
                    UPDATE import_tasks
                    SET status = 'completed',
                        record_id = ?,
                        merged_into_existing = ?,
                        member_action = ?,
                        patient_name = ?,
                        patient_gender = ?,
                        parsed_json = ?,
                        warnings_json = ?,
                        error_message = NULL,
                        updated_at = datetime('now', 'localtime')
                    WHERE id = ?
                    """,
                    (
                        record_detail["id"],
                        1 if merged else 0,
                        member_action,
                        patient_name,
                        patient_gender,
                        json.dumps(parsed, ensure_ascii=False),
                        json.dumps(warnings, ensure_ascii=False),
                        task_id,
                    ),
                )
            recompute_batch_status(conn, batch_id)
            conn.commit()

    async def _process_one(self, task_data: dict[str, Any]) -> None:
        task_id = str(task_data["id"])
        batch_id = str(task_data["batch_id"])
        original_name = str(task_data["original_name"])
        attachment = _load_json_dict(task_data["attachment_json"])
        merge_same_visit = bool(task_data["merge_same_visit"])
        explicit_member_id = _clean_str(task_data.get("explicit_member_id"))
        api_key = ""

        try:
            runtime_cfg = await asyncio.to_thread(self._settings_service.get_ai_runtime_config)
            api_key = runtime_cfg.api_key
            filename = _clean_str(attachment.get("filename")) or _clean_str(attachment.get("url"))
            if not filename:
                raise AIParseError("附件元数据缺失，无法解析")
            path = self._storage.resolve_safe_path(filename)
            input_file = ParseInputFile(
                path=path,
                original_name=original_name,
                kind="pdf" if attachment.get("kind") == "pdf" else "image",
                mime_type=str(attachment.get("mime_type") or ""),
            )
            result = await parse_medical_files(
                [input_file],
                runtime_cfg,
                client_factory=self._ai_client_factory,
                default_type="report",
            )
            await asyncio.to_thread(
                self._finish_task_parsed,
                task_id=task_id,
                batch_id=batch_id,
                original_name=original_name,
                attachment=attachment,
                merge_same_visit=merge_same_visit,
                explicit_member_id=explicit_member_id,
                parsed=result.to_dict(),
                warnings=result.warnings,
            )
        except asyncio.CancelledError:
            raise
        except (AIConfigurationError, AIParseError, FileValidationError) as exc:
            await asyncio.to_thread(
                self._finish_task_error,
                task_id,
                batch_id,
                _redact_secret(str(exc), api_key),
            )
        except Exception as exc:
            logger.exception("Batch import task %s failed unexpectedly", task_id)
            await asyncio.to_thread(
                self._finish_task_error,
                task_id,
                batch_id,
                f"处理失败：{_redact_secret(str(exc), api_key)}",
            )
        finally:
            if self._semaphore is not None:
                self._semaphore.release()
            self.notify()

    async def _dispatch_loop(self) -> None:
        assert self._stop_event is not None
        assert self._wakeup_event is not None
        assert self._semaphore is not None

        while not self._stop_event.is_set():
            await self._semaphore.acquire()
            if self._stop_event.is_set():
                self._semaphore.release()
                break
            claimed = await asyncio.to_thread(self._claim_next_task)
            if claimed is None:
                self._semaphore.release()
                self._wakeup_event.clear()
                # 二次检查避免 clear 前恰好 notify() 导致错过唤醒
                has_pending = await asyncio.to_thread(self._has_pending)
                if has_pending or self._stop_event.is_set():
                    continue
                with suppress(TimeoutError):
                    await asyncio.wait_for(self._wakeup_event.wait(), timeout=5.0)
                continue

            worker_task = asyncio.create_task(
                self._process_one(claimed), name=f"batch-import-task-{claimed['id']}"
            )
            self._active_tasks.add(worker_task)
            worker_task.add_done_callback(self._active_tasks.discard)

    def _has_pending(self) -> bool:
        with self._db.connect() as conn:
            row = conn.execute(
                "SELECT 1 FROM import_tasks WHERE status = 'pending' LIMIT 1"
            ).fetchone()
            return row is not None

    async def wait_idle(self, timeout: float = 10.0) -> bool:
        """等待队列中全部 pending / processing 任务完成（供集成测试使用）。"""
        loop = asyncio.get_running_loop()
        deadline = loop.time() + timeout
        while loop.time() < deadline:
            with self._db.connect() as conn:
                busy = int(
                    conn.execute(
                        "SELECT COUNT(*) FROM import_tasks WHERE status IN ('pending', 'processing')"
                    ).fetchone()[0]
                )
            if busy == 0 and not self._active_tasks:
                return True
            await asyncio.sleep(0.02)
        return False
