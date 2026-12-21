"""用药记录路由。"""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request, status

from family_doctor.routers.deps import get_db, serialize_medication
from family_doctor.schemas import DeleteOut, MedicationCreate, MedicationOut, MedicationUpdate

router = APIRouter(prefix="/api/medications", tags=["medications"])


def _fetch_medication(conn: Any, med_id: str) -> dict[str, Any]:
    row = conn.execute(
        """
        SELECT med.*, m.name AS member_name
        FROM medications med
        JOIN members m ON m.id = med.member_id
        WHERE med.id = ?
        """,
        (med_id,),
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="用药记录不存在")
    return serialize_medication(row)


@router.get("", response_model=list[MedicationOut])
def list_medications(
    request: Request,
    member_id: str | None = Query(default=None),
) -> list[dict[str, Any]]:
    db = get_db(request)
    with db.connect() as conn:
        if member_id:
            rows = conn.execute(
                """
                SELECT med.*, m.name AS member_name
                FROM medications med
                JOIN members m ON m.id = med.member_id
                WHERE med.member_id = ?
                ORDER BY med.is_active DESC, COALESCE(med.start_date, substr(med.created_at, 1, 10)) DESC
                """,
                (member_id,),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT med.*, m.name AS member_name
                FROM medications med
                JOIN members m ON m.id = med.member_id
                ORDER BY med.is_active DESC, COALESCE(med.start_date, substr(med.created_at, 1, 10)) DESC
                """
            ).fetchall()
        return [serialize_medication(row) for row in rows]


@router.post("", response_model=MedicationOut, status_code=status.HTTP_201_CREATED)
def create_medication(payload: MedicationCreate, request: Request) -> dict[str, Any]:
    cleaned_name = payload.name.strip()
    if not cleaned_name:
        raise HTTPException(status_code=400, detail="药品名称不能为空")
    normalized_record_id = (
        payload.record_id.strip() if payload.record_id and payload.record_id.strip() else None
    )

    db = get_db(request)
    med_id = uuid.uuid4().hex
    with db.connect() as conn:
        if (
            conn.execute("SELECT 1 FROM members WHERE id = ?", (payload.member_id,)).fetchone()
            is None
        ):
            raise HTTPException(status_code=404, detail="家庭成员不存在")
        if normalized_record_id:
            rec = conn.execute(
                "SELECT member_id FROM medical_records WHERE id = ?",
                (normalized_record_id,),
            ).fetchone()
            if rec is None:
                raise HTTPException(status_code=404, detail="关联医疗记录不存在")
            if rec["member_id"] != payload.member_id:
                raise HTTPException(status_code=400, detail="用药成员必须与关联记录一致")
        conn.execute(
            """
            INSERT INTO medications (
                id, member_id, record_id, name, dosage, frequency,
                start_date, end_date, notes, is_active
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                med_id,
                payload.member_id,
                normalized_record_id,
                cleaned_name,
                payload.dosage,
                payload.frequency,
                payload.start_date or None,
                payload.end_date or None,
                payload.notes,
                1 if payload.is_active else 0,
            ),
        )
        result = _fetch_medication(conn, med_id)
        conn.commit()
        return result


@router.put("/{med_id}", response_model=MedicationOut)
def update_medication(med_id: str, payload: MedicationUpdate, request: Request) -> dict[str, Any]:
    db = get_db(request)
    with db.connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        existing = conn.execute("SELECT * FROM medications WHERE id = ?", (med_id,)).fetchone()
        if existing is None:
            raise HTTPException(status_code=404, detail="用药记录不存在")
        data = payload.model_dump(exclude_unset=True)
        if "name" in data:
            if data["name"] is None or not data["name"].strip():
                raise HTTPException(status_code=400, detail="药品名称不能为空")
            name = data["name"].strip()
        else:
            name = existing["name"]
        if "is_active" in data:
            if data["is_active"] is None:
                raise HTTPException(status_code=400, detail="is_active 不能为 null")
            is_active = bool(data["is_active"])
        else:
            is_active = bool(existing["is_active"])

        if "record_id" in data:
            raw_rid = data["record_id"]
            record_id = raw_rid.strip() if raw_rid and raw_rid.strip() else None
        else:
            record_id = existing["record_id"]

        if record_id:
            rec = conn.execute(
                "SELECT member_id FROM medical_records WHERE id = ?",
                (record_id,),
            ).fetchone()
            if rec is None:
                raise HTTPException(status_code=404, detail="关联医疗记录不存在")
            if rec["member_id"] != existing["member_id"]:
                raise HTTPException(status_code=400, detail="用药成员必须与关联记录一致")

        conn.execute(
            """
            UPDATE medications
            SET record_id = ?, name = ?, dosage = ?, frequency = ?,
                start_date = ?, end_date = ?, notes = ?, is_active = ?
            WHERE id = ?
            """,
            (
                record_id,
                name,
                data.get("dosage", existing["dosage"]),
                data.get("frequency", existing["frequency"]),
                (data.get("start_date", existing["start_date"]) or None),
                (data.get("end_date", existing["end_date"]) or None),
                data.get("notes", existing["notes"]),
                1 if is_active else 0,
                med_id,
            ),
        )
        result = _fetch_medication(conn, med_id)
        conn.commit()
        return result


@router.delete("/{med_id}", response_model=DeleteOut)
def delete_medication(med_id: str, request: Request) -> DeleteOut:
    db = get_db(request)
    with db.connect() as conn:
        cursor = conn.execute("DELETE FROM medications WHERE id = ?", (med_id,))
        conn.commit()
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="用药记录不存在")
    return DeleteOut(deleted=True)
