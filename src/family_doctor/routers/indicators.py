"""体检指标单项管理与检索路由。"""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request, status

from family_doctor.routers.deps import (
    escape_like,
    get_db,
    prepare_indicator_fields,
    serialize_indicator,
)
from family_doctor.schemas import (
    DeleteOut,
    IndicatorCreate,
    IndicatorOut,
    IndicatorUpdate,
    RenormalizeApplyOut,
    RenormalizePreviewOut,
    RenormalizeRequest,
)
from family_doctor.services.indicator_renormalizer import apply_renormalize, preview_renormalize

router = APIRouter(prefix="/api/indicators", tags=["indicators"])


def _fetch_indicator(conn: Any, indicator_id: str) -> dict[str, Any]:
    row = conn.execute(
        """
        SELECT i.*, m.name AS member_name, r.title AS record_title, r.hospital AS hospital
        FROM checkup_indicators i
        JOIN members m ON m.id = i.member_id
        JOIN medical_records r ON r.id = i.record_id
        WHERE i.id = ?
        """,
        (indicator_id,),
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="指标不存在")
    return serialize_indicator(row)


@router.get("", response_model=list[IndicatorOut])
def list_indicators(
    request: Request,
    member_id: str | None = Query(default=None),
    record_id: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    category: str | None = Query(default=None),
    q: str | None = Query(default=None),
) -> list[dict[str, Any]]:
    db = get_db(request)
    clauses: list[str] = []
    params: list[Any] = []

    if member_id:
        clauses.append("i.member_id = ?")
        params.append(member_id)
    if record_id:
        clauses.append("i.record_id = ?")
        params.append(record_id)
    if status_filter:
        if status_filter == "abnormal_any":
            clauses.append("i.status IN ('high', 'low', 'abnormal')")
        else:
            clauses.append("i.status = ?")
            params.append(status_filter)
    if category:
        clauses.append("i.category = ?")
        params.append(category)
    if q and q.strip():
        like = f"%{escape_like(q.strip())}%"
        clauses.append(
            "(i.name LIKE ? ESCAPE '\\' OR i.canonical_name LIKE ? ESCAPE '\\' OR COALESCE(i.code, '') LIKE ? ESCAPE '\\')"
        )
        params.extend([like, like, like])

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    sql = f"""
        SELECT i.*, m.name AS member_name, r.title AS record_title, r.hospital AS hospital
        FROM checkup_indicators i
        JOIN members m ON m.id = i.member_id
        JOIN medical_records r ON r.id = i.record_id
        {where_sql}
        ORDER BY COALESCE(i.measured_at, r.visit_date, substr(i.created_at, 1, 10)) DESC,
                 i.category ASC, i.canonical_name ASC
    """
    with db.connect() as conn:
        rows = conn.execute(sql, params).fetchall()
        return [serialize_indicator(row) for row in rows]


@router.post("/renormalize/preview", response_model=RenormalizePreviewOut)
def preview_indicator_renormalize(
    request: Request,
    payload: RenormalizeRequest | None = None,
) -> dict[str, Any]:
    body = payload or RenormalizeRequest()
    db = get_db(request)
    with db.connect() as conn:
        return preview_renormalize(conn, remove_invoice_items=body.remove_invoice_items)


@router.post("/renormalize/apply", response_model=RenormalizeApplyOut)
def apply_indicator_renormalize(
    request: Request,
    payload: RenormalizeRequest | None = None,
) -> dict[str, Any]:
    body = payload or RenormalizeRequest()
    db = get_db(request)
    with db.connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        result = apply_renormalize(conn, remove_invoice_items=body.remove_invoice_items)
        conn.commit()
        return result


@router.post("", response_model=IndicatorOut, status_code=status.HTTP_201_CREATED)
def create_indicator(payload: IndicatorCreate, request: Request) -> dict[str, Any]:
    db = get_db(request)
    indicator_id = uuid.uuid4().hex
    with db.connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        rec = conn.execute(
            "SELECT member_id, visit_date FROM medical_records WHERE id = ?",
            (payload.record_id,),
        ).fetchone()
        if rec is None:
            raise HTTPException(status_code=404, detail="关联医疗记录不存在")
        member_id = payload.member_id or rec["member_id"]
        if member_id != rec["member_id"]:
            raise HTTPException(status_code=400, detail="指标所属成员必须与关联记录一致")
        member_row = conn.execute(
            "SELECT gender FROM members WHERE id = ?",
            (member_id,),
        ).fetchone()
        if member_row is None:
            raise HTTPException(status_code=404, detail="家庭成员不存在")
        prepared = prepare_indicator_fields(
            name=payload.name,
            value_text=payload.value_text,
            canonical_name_override=payload.canonical_name,
            code=payload.code,
            category=payload.category,
            value_num=payload.value_num,
            unit=payload.unit,
            ref_low=payload.ref_low,
            ref_high=payload.ref_high,
            ref_range=payload.ref_range,
            status=payload.status,
            measured_at=payload.measured_at or rec["visit_date"],
            notes=payload.notes,
            gender=member_row["gender"],
            raw_category=payload.raw_category,
            raw_name=payload.raw_name,
            raw_value_text=payload.raw_value_text,
            raw_unit=payload.raw_unit,
            raw_ref_range=payload.raw_ref_range,
            source_group_id=payload.source_group_id,
            category_override=payload.category,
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
                indicator_id,
                payload.record_id,
                member_id,
                prepared["category"],
                prepared["name"],
                prepared["canonical_name"],
                prepared["canonical_code"],
                prepared["code"],
                prepared["value_type"],
                prepared["value_num"],
                prepared["value_text"],
                prepared["unit"],
                prepared["ref_low"],
                prepared["ref_high"],
                prepared["ref_range"],
                prepared["status"],
                prepared["measured_at"],
                prepared["notes"],
                prepared["raw_category"],
                prepared["raw_name"],
                prepared["raw_value_text"],
                prepared["raw_unit"],
                prepared["raw_ref_range"],
                prepared["source_group_id"],
            ),
        )
        result = _fetch_indicator(conn, indicator_id)
        conn.commit()
        return result


@router.put("/{indicator_id}", response_model=IndicatorOut)
def update_indicator(
    indicator_id: str,
    payload: IndicatorUpdate,
    request: Request,
) -> dict[str, Any]:
    db = get_db(request)
    with db.connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        existing = conn.execute(
            "SELECT * FROM checkup_indicators WHERE id = ?",
            (indicator_id,),
        ).fetchone()
        if existing is None:
            raise HTTPException(status_code=404, detail="指标不存在")
        data = payload.model_dump(exclude_unset=True)

        if "name" in data:
            if data["name"] is None or not data["name"].strip():
                raise HTTPException(status_code=400, detail="指标名称不能为空")
            name = data["name"].strip()
        else:
            name = existing["name"]

        if "value_text" in data:
            if data["value_text"] is None:
                raise HTTPException(status_code=400, detail="指标结果不能为空")
            value_text = data["value_text"]
        else:
            value_text = existing["value_text"]

        name_changed = name != existing["name"]
        code = data["code"] if "code" in data else (None if name_changed else existing["code"])
        category = (
            data["category"]
            if "category" in data
            else (None if name_changed else existing["category"])
        )
        value_num = (
            data["value_num"]
            if "value_num" in data
            else (None if "value_text" in data else existing["value_num"])
        )
        ref_range = data["ref_range"] if "ref_range" in data else existing["ref_range"]
        ref_low = (
            data["ref_low"]
            if "ref_low" in data
            else (None if "ref_range" in data else existing["ref_low"])
        )
        ref_high = (
            data["ref_high"]
            if "ref_high" in data
            else (None if "ref_range" in data else existing["ref_high"])
        )
        explicit_status = (
            data["status"]
            if "status" in data
            else (
                None
                if any(
                    k in data
                    for k in ("value_text", "value_num", "ref_range", "ref_low", "ref_high")
                )
                else existing["status"]
            )
        )

        member_row = conn.execute(
            "SELECT gender FROM members WHERE id = ?",
            (existing["member_id"],),
        ).fetchone()
        member_gender = member_row["gender"] if member_row else None

        value_or_ref_changed = any(
            k in data
            for k in ("value_text", "value_num", "ref_range", "ref_low", "ref_high", "unit")
        )
        core_edited = name_changed or value_or_ref_changed
        effective_unit = data["unit"] if "unit" in data else existing["unit"]
        # 核心字段被编辑时原子重置全部 raw_* 并解除 source_group_id，防止后续重洗/整单保存产生新旧失配
        if core_edited:
            raw_category_to_store = (
                data["category"]
                if "category" in data
                else (None if name_changed else existing["category"])
            )
            raw_name_to_store = name
            raw_value_to_store = value_text
            raw_unit_to_store = effective_unit
            raw_ref_to_store = ref_range
            source_group_to_store = None
        else:
            raw_category_to_store = (
                data["category"] if "category" in data else existing["raw_category"]
            )
            raw_name_to_store = existing["raw_name"]
            raw_value_to_store = existing["raw_value_text"]
            raw_unit_to_store = existing["raw_unit"]
            raw_ref_to_store = existing["raw_ref_range"]
            source_group_to_store = existing["source_group_id"]

        if "category" in data:
            category_override_to_pass = data["category"]
        elif not name_changed:
            category_override_to_pass = existing["category"]
        else:
            category_override_to_pass = None

        prepared = prepare_indicator_fields(
            name=name,
            value_text=value_text,
            code=code,
            category=category,
            value_num=value_num,
            unit=effective_unit,
            ref_low=ref_low,
            ref_high=ref_high,
            ref_range=ref_range,
            status=explicit_status,
            measured_at=data.get("measured_at", existing["measured_at"]),
            notes=data.get("notes", existing["notes"]),
            gender=member_gender,
            raw_category=raw_category_to_store,
            raw_name=raw_name_to_store,
            raw_value_text=raw_value_to_store,
            raw_unit=raw_unit_to_store,
            raw_ref_range=raw_ref_to_store,
            source_group_id=source_group_to_store,
            allow_split=False,
            prefer_raw=False,
            category_override=category_override_to_pass,
        )
        conn.execute(
            """
            UPDATE checkup_indicators
            SET category = ?, name = ?, canonical_name = ?, canonical_code = ?, code = ?,
                value_type = ?, value_num = ?, value_text = ?, unit = ?, ref_low = ?, ref_high = ?,
                ref_range = ?, status = ?, measured_at = ?, notes = ?,
                raw_category = ?, raw_name = ?, raw_value_text = ?, raw_unit = ?, raw_ref_range = ?,
                source_group_id = ?
            WHERE id = ?
            """,
            (
                prepared["category"],
                prepared["name"],
                prepared["canonical_name"],
                prepared["canonical_code"],
                prepared["code"],
                prepared["value_type"],
                prepared["value_num"],
                prepared["value_text"],
                prepared["unit"],
                prepared["ref_low"],
                prepared["ref_high"],
                prepared["ref_range"],
                prepared["status"],
                prepared["measured_at"],
                prepared["notes"],
                prepared["raw_category"],
                prepared["raw_name"],
                prepared["raw_value_text"],
                prepared["raw_unit"],
                prepared["raw_ref_range"],
                prepared["source_group_id"],
                indicator_id,
            ),
        )
        if core_edited and existing["source_group_id"]:
            _detach_source_group_siblings(
                conn,
                record_id=str(existing["record_id"]),
                source_group_id=str(existing["source_group_id"]),
                exclude_id=indicator_id,
            )
        result = _fetch_indicator(conn, indicator_id)
        conn.commit()
        return result


def _detach_source_group_siblings(
    conn: Any,
    *,
    record_id: str,
    source_group_id: str,
    exclude_id: str | None = None,
) -> None:
    """拆分源组一侧被修改或删除后，同步解绑其余兄弟行并固化其已规整快照，防止重洗复活旧值。"""
    if exclude_id is not None:
        conn.execute(
            """
            UPDATE checkup_indicators
            SET raw_name = name, raw_category = category, raw_value_text = value_text,
                raw_unit = unit, raw_ref_range = ref_range, source_group_id = NULL
            WHERE record_id = ? AND source_group_id = ? AND id != ?
            """,
            (record_id, source_group_id, exclude_id),
        )
    else:
        conn.execute(
            """
            UPDATE checkup_indicators
            SET raw_name = name, raw_category = category, raw_value_text = value_text,
                raw_unit = unit, raw_ref_range = ref_range, source_group_id = NULL
            WHERE record_id = ? AND source_group_id = ?
            """,
            (record_id, source_group_id),
        )


@router.delete("/{indicator_id}", response_model=DeleteOut)
def delete_indicator(indicator_id: str, request: Request) -> DeleteOut:
    db = get_db(request)
    with db.connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        existing = conn.execute(
            "SELECT record_id, source_group_id FROM checkup_indicators WHERE id = ?",
            (indicator_id,),
        ).fetchone()
        if existing is None:
            raise HTTPException(status_code=404, detail="指标不存在")
        conn.execute("DELETE FROM checkup_indicators WHERE id = ?", (indicator_id,))
        if existing["source_group_id"]:
            _detach_source_group_siblings(
                conn,
                record_id=str(existing["record_id"]),
                source_group_id=str(existing["source_group_id"]),
            )
        conn.commit()
    return DeleteOut(deleted=True)
