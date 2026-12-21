"""家庭成员与关联档案查询路由。"""

from __future__ import annotations

import uuid
from collections import defaultdict
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request, status

from family_doctor.routers.deps import (
    cleanup_attachments,
    get_db,
    get_storage,
    load_json_list,
    serialize_indicator,
    serialize_medication,
    serialize_record,
    serialize_symptom,
)
from family_doctor.schemas import (
    DeleteOut,
    IndicatorGroupOut,
    IndicatorOut,
    IndicatorTrendOut,
    IndicatorTrendPointOut,
    MedicationOut,
    MemberCreate,
    MemberIndicatorsSummaryOut,
    MemberOut,
    MemberUpdate,
    RecordOut,
    SymptomOut,
)

router = APIRouter(prefix="/api/members", tags=["members"])


def _fetch_member_row(conn: Any, member_id: str) -> Any:
    row = conn.execute("SELECT * FROM members WHERE id = ?", (member_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="家庭成员不存在")
    return row


def _serialize_member(conn: Any, row: Any) -> dict[str, Any]:
    record_count = conn.execute(
        "SELECT COUNT(*) FROM medical_records WHERE member_id = ?",
        (row["id"],),
    ).fetchone()[0]
    abnormal_count = conn.execute(
        """
        WITH ranked AS (
            SELECT i.canonical_name, i.status,
                   ROW_NUMBER() OVER (
                       PARTITION BY i.canonical_name
                       ORDER BY COALESCE(i.measured_at, r.visit_date, substr(i.created_at, 1, 10)) DESC,
                                i.created_at DESC, i.rowid DESC
                   ) AS rn
            FROM checkup_indicators i
            JOIN medical_records r ON r.id = i.record_id
            WHERE i.member_id = ?
        )
        SELECT COUNT(*) FROM ranked WHERE rn = 1 AND status != 'normal'
        """,
        (row["id"],),
    ).fetchone()[0]
    return {
        "id": row["id"],
        "name": row["name"],
        "relation": row["relation"],
        "gender": row["gender"],
        "birthday": row["birthday"],
        "blood_type": row["blood_type"],
        "allergies": row["allergies"],
        "chronic_diseases": row["chronic_diseases"],
        "avatar": row["avatar"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "record_count": int(record_count),
        "abnormal_count": int(abnormal_count),
    }


@router.get("", response_model=list[MemberOut])
def list_members(request: Request) -> list[dict[str, Any]]:
    db = get_db(request)
    with db.connect() as conn:
        conn.execute("BEGIN")
        rows = conn.execute("SELECT * FROM members ORDER BY created_at ASC, rowid ASC").fetchall()
        result = [_serialize_member(conn, row) for row in rows]
        conn.commit()
        return result


@router.get("/{member_id}", response_model=MemberOut)
def get_member(member_id: str, request: Request) -> dict[str, Any]:
    db = get_db(request)
    with db.connect() as conn:
        conn.execute("BEGIN")
        row = _fetch_member_row(conn, member_id)
        result = _serialize_member(conn, row)
        conn.commit()
        return result


@router.post("", response_model=MemberOut, status_code=status.HTTP_201_CREATED)
def create_member(payload: MemberCreate, request: Request) -> dict[str, Any]:
    cleaned_name = payload.name.strip()
    if not cleaned_name:
        raise HTTPException(status_code=400, detail="姓名不能为空")
    db = get_db(request)
    member_id = uuid.uuid4().hex
    with db.connect() as conn:
        conn.execute(
            """
            INSERT INTO members (id, name, relation, gender, birthday, blood_type, allergies, chronic_diseases, avatar)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                member_id,
                cleaned_name,
                payload.relation,
                payload.gender,
                payload.birthday or None,
                payload.blood_type,
                payload.allergies,
                payload.chronic_diseases,
                payload.avatar,
            ),
        )
        row = _fetch_member_row(conn, member_id)
        result = _serialize_member(conn, row)
        conn.commit()
        return result


@router.put("/{member_id}", response_model=MemberOut)
def update_member(member_id: str, payload: MemberUpdate, request: Request) -> dict[str, Any]:
    db = get_db(request)
    with db.connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        existing = _fetch_member_row(conn, member_id)
        data = payload.model_dump(exclude_unset=True)
        if "name" in data:
            if data["name"] is None or not data["name"].strip():
                raise HTTPException(status_code=400, detail="姓名不能为空")
            name = data["name"].strip()
        else:
            name = existing["name"]
        conn.execute(
            """
            UPDATE members
            SET name = ?, relation = ?, gender = ?, birthday = ?, blood_type = ?,
                allergies = ?, chronic_diseases = ?, avatar = ?,
                updated_at = datetime('now', 'localtime')
            WHERE id = ?
            """,
            (
                name,
                data.get("relation", existing["relation"]),
                data.get("gender", existing["gender"]),
                (data.get("birthday", existing["birthday"]) or None),
                data.get("blood_type", existing["blood_type"]),
                data.get("allergies", existing["allergies"]),
                data.get("chronic_diseases", existing["chronic_diseases"]),
                data.get("avatar", existing["avatar"]),
                member_id,
            ),
        )
        row = _fetch_member_row(conn, member_id)
        result = _serialize_member(conn, row)
        conn.commit()
        return result


@router.delete("/{member_id}", response_model=DeleteOut)
def delete_member(member_id: str, request: Request) -> DeleteOut:
    db = get_db(request)
    storage = get_storage(request)
    all_attachments: list[dict[str, Any]] = []
    with db.connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        _fetch_member_row(conn, member_id)
        rec_rows = conn.execute(
            "SELECT attachments FROM medical_records WHERE member_id = ?",
            (member_id,),
        ).fetchall()
        for r in rec_rows:
            all_attachments.extend(load_json_list(r["attachments"]))
        cursor = conn.execute("DELETE FROM members WHERE id = ?", (member_id,))
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="家庭成员不存在")
        conn.commit()
    cleanup_attachments(storage, all_attachments)
    return DeleteOut(deleted=True)


@router.get("/{member_id}/records", response_model=list[RecordOut])
def get_member_records(member_id: str, request: Request) -> list[dict[str, Any]]:
    db = get_db(request)
    with db.connect() as conn:
        _fetch_member_row(conn, member_id)
        rows = conn.execute(
            """
            SELECT r.*, m.name AS member_name,
                   (SELECT COUNT(*) FROM checkup_indicators i WHERE i.record_id = r.id) AS indicator_count,
                   (SELECT COUNT(*) FROM checkup_indicators i WHERE i.record_id = r.id AND i.status != 'normal') AS abnormal_count
            FROM medical_records r
            JOIN members m ON m.id = r.member_id
            WHERE r.member_id = ?
            ORDER BY COALESCE(r.visit_date, substr(r.created_at, 1, 10)) DESC, r.created_at DESC
            """,
            (member_id,),
        ).fetchall()
        return [serialize_record(row) for row in rows]


@router.get("/{member_id}/indicators", response_model=MemberIndicatorsSummaryOut)
def get_member_indicators_summary(member_id: str, request: Request) -> MemberIndicatorsSummaryOut:
    db = get_db(request)
    with db.connect() as conn:
        _fetch_member_row(conn, member_id)
        rows = conn.execute(
            """
            WITH ranked AS (
                SELECT i.*, m.name AS member_name, r.title AS record_title, r.hospital AS hospital,
                       ROW_NUMBER() OVER (
                           PARTITION BY i.canonical_name
                           ORDER BY COALESCE(i.measured_at, r.visit_date, substr(i.created_at, 1, 10)) DESC,
                                    i.created_at DESC, i.rowid DESC
                       ) AS rn
                FROM checkup_indicators i
                JOIN members m ON m.id = i.member_id
                JOIN medical_records r ON r.id = i.record_id
                WHERE i.member_id = ?
            )
            SELECT * FROM ranked WHERE rn = 1
            ORDER BY category ASC, canonical_name ASC
            """,
            (member_id,),
        ).fetchall()

    latest_items = [IndicatorOut(**serialize_indicator(row)) for row in rows]
    abnormal = [item for item in latest_items if item.status != "normal"]
    grouped: dict[str, list[IndicatorOut]] = defaultdict(list)
    for item in latest_items:
        grouped[item.category].append(item)

    groups = [
        IndicatorGroupOut(category=cat, items=items)
        for cat, items in sorted(grouped.items(), key=lambda kv: kv[0])
    ]
    return MemberIndicatorsSummaryOut(
        member_id=member_id,
        total_count=len(latest_items),
        abnormal_count=len(abnormal),
        categories=[g.category for g in groups],
        abnormal=abnormal,
        groups=groups,
    )


@router.get("/{member_id}/indicators/trend", response_model=IndicatorTrendOut)
def get_member_indicator_trend(
    member_id: str,
    request: Request,
    name: str = Query(..., min_length=1, description="标准指标名 canonical_name"),
) -> IndicatorTrendOut:
    db = get_db(request)
    with db.connect() as conn:
        _fetch_member_row(conn, member_id)
        rows = conn.execute(
            """
            SELECT i.*, r.title AS record_title, r.hospital AS hospital,
                   COALESCE(i.measured_at, r.visit_date, substr(i.created_at, 1, 10)) AS sort_date
            FROM checkup_indicators i
            JOIN medical_records r ON r.id = i.record_id
            WHERE i.member_id = ? AND (i.canonical_name = ? OR i.name = ?)
            ORDER BY sort_date ASC, i.created_at ASC, i.rowid ASC
            """,
            (member_id, name.strip(), name.strip()),
        ).fetchall()

    if not rows:
        return IndicatorTrendOut(
            member_id=member_id,
            canonical_name=name.strip(),
            code=None,
            category="其他",
            unit=None,
            points=[],
        )

    latest = rows[-1]
    points = [
        IndicatorTrendPointOut(
            id=row["id"],
            record_id=row["record_id"],
            record_title=row["record_title"],
            hospital=row["hospital"],
            measured_at=row["sort_date"],
            value_num=row["value_num"],
            value_text=row["value_text"],
            unit=row["unit"],
            ref_low=row["ref_low"],
            ref_high=row["ref_high"],
            ref_range=row["ref_range"],
            status=row["status"],
            notes=row["notes"],
        )
        for row in rows
    ]
    return IndicatorTrendOut(
        member_id=member_id,
        canonical_name=latest["canonical_name"],
        code=latest["code"],
        category=latest["category"],
        unit=latest["unit"],
        points=points,
    )


@router.get("/{member_id}/symptoms", response_model=list[SymptomOut])
def get_member_symptoms(member_id: str, request: Request) -> list[dict[str, Any]]:
    db = get_db(request)
    with db.connect() as conn:
        _fetch_member_row(conn, member_id)
        rows = conn.execute(
            """
            SELECT s.*, m.name AS member_name
            FROM symptom_logs s
            JOIN members m ON m.id = s.member_id
            WHERE s.member_id = ?
            ORDER BY s.logged_at DESC, s.created_at DESC
            """,
            (member_id,),
        ).fetchall()
        return [serialize_symptom(row) for row in rows]


@router.get("/{member_id}/medications", response_model=list[MedicationOut])
def get_member_medications(member_id: str, request: Request) -> list[dict[str, Any]]:
    db = get_db(request)
    with db.connect() as conn:
        _fetch_member_row(conn, member_id)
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
        return [serialize_medication(row) for row in rows]
