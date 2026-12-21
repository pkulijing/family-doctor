"""数据备份与导出路由：SQLite 热备份下载与不含密钥的 JSON 导出。"""

from __future__ import annotations

import json
import shutil
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse, JSONResponse
from starlette.background import BackgroundTask

from family_doctor.routers.deps import get_db, load_json_list

router = APIRouter(prefix="/api/backup", tags=["backup"])


@router.get("/db")
def download_db_backup(request: Request) -> FileResponse:
    db = get_db(request)
    temp_dir = Path(tempfile.mkdtemp(prefix="family_doctor_backup_"))
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    filename = f"family-doctor-backup-{stamp}.db"
    backup_path = temp_dir / filename
    try:
        db.backup_to(backup_path)
    except Exception:
        shutil.rmtree(temp_dir, ignore_errors=True)
        raise

    return FileResponse(
        path=backup_path,
        media_type="application/octet-stream",
        filename=filename,
        background=BackgroundTask(shutil.rmtree, temp_dir, ignore_errors=True),
    )


@router.get("/json")
def export_json_backup(request: Request) -> JSONResponse:
    db = get_db(request)
    with db.connect() as conn:
        conn.execute("BEGIN")
        members = [
            dict(r)
            for r in conn.execute("SELECT * FROM members ORDER BY created_at ASC").fetchall()
        ]
        records_raw = conn.execute(
            "SELECT * FROM medical_records ORDER BY created_at ASC"
        ).fetchall()
        records: list[dict[str, Any]] = []
        for r in records_raw:
            item = dict(r)
            item["attachments"] = load_json_list(r["attachments"])
            item["tags"] = load_json_list(r["tags"])
            records.append(item)
        indicators = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM checkup_indicators ORDER BY created_at ASC"
            ).fetchall()
        ]
        symptoms_raw = conn.execute("SELECT * FROM symptom_logs ORDER BY created_at ASC").fetchall()
        symptoms: list[dict[str, Any]] = []
        for r in symptoms_raw:
            item = dict(r)
            item["body_parts"] = load_json_list(r["body_parts"])
            symptoms.append(item)
        medications = [
            dict(r)
            for r in conn.execute("SELECT * FROM medications ORDER BY created_at ASC").fetchall()
        ]
        conn.commit()
        for med in medications:
            med["is_active"] = bool(med["is_active"])

    payload = {
        "schema_version": 1,
        "exported_at": datetime.now().isoformat(timespec="seconds"),
        "members": members,
        "medical_records": records,
        "checkup_indicators": indicators,
        "symptom_logs": symptoms,
        "medications": medications,
    }
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    content = json.dumps(payload, ensure_ascii=False, indent=2)
    return JSONResponse(
        content=json.loads(content),
        headers={
            "Content-Disposition": f'attachment; filename="family-doctor-backup-{stamp}.json"'
        },
    )
