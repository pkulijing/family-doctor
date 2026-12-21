"""症状日记路由。"""

from __future__ import annotations

import json
import uuid
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request, status

from family_doctor.routers.deps import get_db, load_json_list, serialize_symptom
from family_doctor.schemas import DeleteOut, SymptomCreate, SymptomOut, SymptomUpdate

router = APIRouter(prefix="/api/symptoms", tags=["symptoms"])


def _fetch_symptom(conn: Any, symptom_id: str) -> dict[str, Any]:
    row = conn.execute(
        """
        SELECT s.*, m.name AS member_name
        FROM symptom_logs s
        JOIN members m ON m.id = s.member_id
        WHERE s.id = ?
        """,
        (symptom_id,),
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="症状记录不存在")
    return serialize_symptom(row)


@router.get("", response_model=list[SymptomOut])
def list_symptoms(
    request: Request,
    member_id: str | None = Query(default=None),
) -> list[dict[str, Any]]:
    db = get_db(request)
    with db.connect() as conn:
        if member_id:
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
        else:
            rows = conn.execute(
                """
                SELECT s.*, m.name AS member_name
                FROM symptom_logs s
                JOIN members m ON m.id = s.member_id
                ORDER BY s.logged_at DESC, s.created_at DESC
                """
            ).fetchall()
        return [serialize_symptom(row) for row in rows]


@router.post("", response_model=SymptomOut, status_code=status.HTTP_201_CREATED)
def create_symptom(payload: SymptomCreate, request: Request) -> dict[str, Any]:
    db = get_db(request)
    symptom_id = uuid.uuid4().hex
    with db.connect() as conn:
        if (
            conn.execute("SELECT 1 FROM members WHERE id = ?", (payload.member_id,)).fetchone()
            is None
        ):
            raise HTTPException(status_code=404, detail="家庭成员不存在")
        if payload.logged_at:
            conn.execute(
                """
                INSERT INTO symptom_logs (
                    id, member_id, symptom, severity, body_parts,
                    description, triggers, relief_methods, logged_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    symptom_id,
                    payload.member_id,
                    payload.symptom.strip(),
                    payload.severity,
                    json.dumps(payload.body_parts, ensure_ascii=False),
                    payload.description,
                    payload.triggers,
                    payload.relief_methods,
                    payload.logged_at,
                ),
            )
        else:
            conn.execute(
                """
                INSERT INTO symptom_logs (
                    id, member_id, symptom, severity, body_parts,
                    description, triggers, relief_methods
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    symptom_id,
                    payload.member_id,
                    payload.symptom.strip(),
                    payload.severity,
                    json.dumps(payload.body_parts, ensure_ascii=False),
                    payload.description,
                    payload.triggers,
                    payload.relief_methods,
                ),
            )
        conn.commit()
        return _fetch_symptom(conn, symptom_id)


@router.put("/{symptom_id}", response_model=SymptomOut)
def update_symptom(symptom_id: str, payload: SymptomUpdate, request: Request) -> dict[str, Any]:
    db = get_db(request)
    with db.connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        existing = conn.execute("SELECT * FROM symptom_logs WHERE id = ?", (symptom_id,)).fetchone()
        if existing is None:
            raise HTTPException(status_code=404, detail="症状记录不存在")
        data = payload.model_dump(exclude_unset=True)
        if "symptom" in data:
            if data["symptom"] is None or not data["symptom"].strip():
                raise HTTPException(status_code=400, detail="症状描述不能为空")
            symptom_text = data["symptom"].strip()
        else:
            symptom_text = existing["symptom"]
        if "logged_at" in data:
            if data["logged_at"] is None or not data["logged_at"].strip():
                raise HTTPException(status_code=400, detail="记录时间不能为空")
            logged_at = data["logged_at"].strip()
        else:
            logged_at = existing["logged_at"]
        if "body_parts" in data:
            if data["body_parts"] is None:
                raise HTTPException(status_code=400, detail="身体部位不能为 null")
            body_parts = data["body_parts"]
        else:
            body_parts = load_json_list(existing["body_parts"])

        conn.execute(
            """
            UPDATE symptom_logs
            SET symptom = ?, severity = ?, body_parts = ?, description = ?,
                triggers = ?, relief_methods = ?, logged_at = ?
            WHERE id = ?
            """,
            (
                symptom_text,
                data.get("severity", existing["severity"]),
                json.dumps(body_parts, ensure_ascii=False),
                data.get("description", existing["description"]),
                data.get("triggers", existing["triggers"]),
                data.get("relief_methods", existing["relief_methods"]),
                logged_at,
                symptom_id,
            ),
        )
        result = _fetch_symptom(conn, symptom_id)
        conn.commit()
        return result


@router.delete("/{symptom_id}", response_model=DeleteOut)
def delete_symptom(symptom_id: str, request: Request) -> DeleteOut:
    db = get_db(request)
    with db.connect() as conn:
        cursor = conn.execute("DELETE FROM symptom_logs WHERE id = ?", (symptom_id,))
        conn.commit()
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="症状记录不存在")
    return DeleteOut(deleted=True)
