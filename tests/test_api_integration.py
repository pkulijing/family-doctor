"""FastAPI 主入口端到端集成测试。"""

from __future__ import annotations

import io
import json
import sqlite3
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pymupdf
from fastapi.testclient import TestClient

from family_doctor.app import create_app
from family_doctor.config import AppConfig


def _build_pdf_bytes(text: str) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_textbox(pymupdf.Rect(50, 50, 550, 750), text)
    data = doc.tobytes()
    doc.close()
    return data


class _MockAIClient:
    def __init__(self, payload: dict[str, Any]) -> None:
        self._payload = payload

    @property
    def chat(self) -> Any:
        payload = self._payload

        class _Completions:
            async def create(self, **kwargs: Any) -> Any:
                return SimpleNamespace(
                    choices=[
                        SimpleNamespace(
                            finish_reason="stop",
                            message=SimpleNamespace(
                                content=json.dumps(payload, ensure_ascii=False)
                            ),
                        )
                    ]
                )

        return SimpleNamespace(completions=_Completions())

    async def close(self) -> None:
        return None


def test_full_family_doctor_workflow_and_static_hosting(tmp_path: Path) -> None:
    static_dir = tmp_path / "dist"
    (static_dir / "assets").mkdir(parents=True)
    (static_dir / "index.html").write_text("<html><body>SPA_INDEX</body></html>", encoding="utf-8")
    (static_dir / "assets" / "app.js").write_text("console.log('ok');", encoding="utf-8")

    mock_ai_output = {
        "type": "report",
        "title": "2026年年度体检",
        "hospital": "协和医院",
        "visit_date": "2026-04-10",
        "ai_summary": "空腹血糖偏高，其余正常",
        "content": "建议控制饮食并复查血糖",
        "indicators": [
            {
                "name": "谷丙转氨酶",
                "value_text": "28",
                "unit": "U/L",
                "ref_range": "9-50",
            },
            {
                "name": "空腹血糖",
                "value_text": "6.7",
                "unit": "mmol/L",
                "ref_range": "3.9-6.1",
            },
        ],
    }

    cfg = AppConfig(
        data_dir=tmp_path / "data",
        static_dir=static_dir,
        ai_base_url="https://ai.example.local/v1",
        ai_api_key="sk-secret-key-9999",
        ai_model="gpt-4o-mini",
    )
    app = create_app(cfg, ai_client_factory=lambda **_: _MockAIClient(mock_ai_output))
    client = TestClient(app)

    # 1. 健康检查与静态 SPA 托管
    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"
    assert health.json()["db_ok"] is True
    assert health.json()["ai_configured"] is True

    assert "SPA_INDEX" in client.get("/").text
    assert "SPA_INDEX" in client.get("/members/abc").text
    assert client.get("/assets/app.js").status_code == 200
    assert client.get("/api/not-exists").status_code == 404
    assert client.get("/uploads/not-exists.pdf").status_code == 404

    # 2. 成员 CRUD
    m_res = client.post(
        "/api/members",
        json={"name": "张三", "relation": "本人", "gender": "male", "blood_type": "A型"},
    )
    assert m_res.status_code == 201
    member_id = m_res.json()["id"]

    # 3. 上传两份跨医院年度体检报告（含真实 PDF 与同义指标归并）
    pdf_2025 = _build_pdf_bytes("2025 Checkup Report Hospital A ALT 22 U/L GLU 5.4 mmol/L " * 4)
    r1_res = client.post(
        "/api/records",
        data={
            "member_id": member_id,
            "type": "report",
            "title": "2025体检报告",
            "hospital": "人民医院",
            "visit_date": "2025-05-01",
            "indicators_json": json.dumps(
                [
                    {"name": "ALT", "value_text": "22", "unit": "U/L", "ref_range": "9-50"},
                    {"name": "GLU", "value_text": "5.4", "unit": "mmol/L", "ref_range": "3.9-6.1"},
                ]
            ),
        },
        files=[("files", ("2025体检.pdf", io.BytesIO(pdf_2025), "application/pdf"))],
    )
    assert r1_res.status_code == 201
    r1 = r1_res.json()
    att1_filename = r1["attachments"][0]["filename"]
    assert (cfg.data_dir / "uploads" / att1_filename).is_file()
    assert client.get(r1["attachments"][0]["url"]).status_code == 200

    pdf_2026 = _build_pdf_bytes("2026 Checkup Report Hospital B ALT 28 U/L GLU 6.7 mmol/L " * 4)
    r2_res = client.post(
        "/api/records",
        data={
            "member_id": member_id,
            "type": "report",
            "title": "2026体检报告",
            "hospital": "协和医院",
            "visit_date": "2026-04-10",
            "indicators_json": json.dumps(
                [
                    {"name": "谷丙转氨酶", "value_text": "28", "unit": "U/L", "ref_range": "9-50"},
                    {
                        "name": "空腹血糖",
                        "value_text": "6.7",
                        "unit": "mmol/L",
                        "ref_range": "3.9-6.1",
                    },
                ]
            ),
        },
        files=[("files", ("2026体检.pdf", io.BytesIO(pdf_2026), "application/pdf"))],
    )
    assert r2_res.status_code == 201
    r2 = r2_res.json()

    # 4. 关键词搜索命中关联指标，年份过滤准确
    search_hits = client.get("/api/records", params={"q": "谷丙转氨酶"}).json()
    assert len(search_hits) == 2
    year_hits = client.get("/api/records", params={"year": "2026"}).json()
    assert [r["id"] for r in year_hits] == [r2["id"]]

    # 5. 成员指标汇总与跨医院历年趋势对比
    summary = client.get(f"/api/members/{member_id}/indicators").json()
    assert summary["total_count"] == 2
    assert summary["abnormal_count"] == 1
    assert summary["abnormal"][0]["canonical_name"] == "空腹血糖 (GLU)"
    assert summary["abnormal"][0]["status"] == "high"

    trend = client.get(
        f"/api/members/{member_id}/indicators/trend",
        params={"name": "丙氨酸氨基转移酶 (ALT)"},
    ).json()
    assert len(trend["points"]) == 2
    assert [p["value_num"] for p in trend["points"]] == [22.0, 28.0]

    # 6. AI 解析（基于已有记录附件 + 直接上传）
    ai_res = client.post("/api/ai/parse", data={"record_id": r2["id"]})
    assert ai_res.status_code == 200
    assert ai_res.json()["hospital"] == "协和医院"
    assert len(ai_res.json()["indicators"]) == 2

    # 7. 编辑记录移除旧附件，验证磁盘物理文件被清理
    upd_res = client.put(
        f"/api/records/{r1['id']}",
        data={
            "title": "2025体检报告（已更新）",
            "keep_attachment_ids": json.dumps([]),
        },
    )
    assert upd_res.status_code == 200
    assert upd_res.json()["attachments"] == []
    assert not (cfg.data_dir / "uploads" / att1_filename).exists()

    # 8. 症状与用药 CRUD
    sym_res = client.post(
        "/api/symptoms",
        json={"member_id": member_id, "symptom": "头痛", "severity": 5, "body_parts": ["头部"]},
    )
    assert sym_res.status_code == 201
    med_res = client.post(
        "/api/medications",
        json={"member_id": member_id, "record_id": r2["id"], "name": "维生素D", "dosage": "1粒/日"},
    )
    assert med_res.status_code == 201
    assert (
        client.put(f"/api/medications/{med_res.json()['id']}", json={"is_active": False}).json()[
            "is_active"
        ]
        is False
    )

    # 9. 设置脱敏与 JSON 导出不含 API Key
    settings_out = client.get("/api/settings").json()
    assert "9999" in settings_out["api_key_masked"]
    assert "sk-secret-key-9999" not in json.dumps(settings_out)

    json_backup = client.get("/api/backup/json")
    assert json_backup.status_code == 200
    assert "sk-secret-key-9999" not in json_backup.text
    assert len(json_backup.json()["members"]) == 1

    # 10. SQLite 热备份可正常读取
    db_backup = client.get("/api/backup/db")
    assert db_backup.status_code == 200
    backup_file = tmp_path / "downloaded.db"
    backup_file.write_bytes(db_backup.content)
    with sqlite3.connect(backup_file) as bconn:
        cnt = bconn.execute("SELECT COUNT(*) FROM checkup_indicators").fetchone()[0]
        assert cnt == 4

    # 11. 删除记录级联删除指标并清理磁盘附件
    r2_att = r2["attachments"][0]["filename"]
    assert (cfg.data_dir / "uploads" / r2_att).is_file()
    assert client.delete(f"/api/records/{r2['id']}").status_code == 200
    assert not (cfg.data_dir / "uploads" / r2_att).exists()
    assert client.get("/api/indicators", params={"record_id": r2["id"]}).json() == []
