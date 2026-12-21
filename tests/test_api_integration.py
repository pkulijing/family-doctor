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


def test_ai_import_auto_match_merge_and_needs_member(tmp_path: Path) -> None:
    long_finding = "前列腺形态大小正常，轮廓光整，实质回声不均匀，内可见点状强回声灶。" * 8
    assert len(long_finding) > 250

    payload_queue: list[dict[str, object]] = [
        # 场景 A：报告姓名含空格，自动匹配已有成员「李靖」，且含超 200 字长描述指标
        {
            "type": "report",
            "patient_name": "李 靖",
            "patient_gender": "男",
            "title": "2026年度体检报告",
            "hospital": "美年大健康",
            "visit_date": "2026年4月1日",
            "indicators": [
                {
                    "name": "前列腺彩超",
                    "value_text": long_finding,
                    "status": "abnormal",
                }
            ],
        },
        # 场景 B：同人 + 同日 + 同医院的复查/处方 → 自动合并进同一条记录
        {
            "type": "prescription",
            "patient_name": "李靖",
            "title": "门诊处方笺",
            "hospital": "美年大健康门诊部",
            "visit_date": "2026/04/01",
            "content": "非那雄胺片 5mg 每日一次",
            "indicators": [
                {
                    "name": "空腹血糖",
                    "value_text": "5.4",
                    "unit": "mmol/L",
                    "ref_range": "3.9-6.1",
                }
            ],
        },
        # 场景 C：未建档姓名「王芳」→ 严格模式默认返回 needs_member，不自动新建成员且清理附件
        {
            "type": "report",
            "patient_name": "姓名：王芳",
            "patient_gender": "女",
            "title": "2026王芳体检报告",
            "visit_date": "2026-05-01",
            "indicators": [],
        },
        # 场景 D：无姓名且仅 1 位成员 → 同样返回 needs_member，不静默回退
        {
            "type": "report",
            "patient_name": None,
            "title": "未知归属报告",
            "indicators": [],
        },
    ]

    class _QueueCompletions:
        async def create(self, **_kwargs: Any) -> Any:
            payload = payload_queue.pop(0)
            return SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        finish_reason="stop",
                        message=SimpleNamespace(content=json.dumps(payload, ensure_ascii=False)),
                    )
                ]
            )

    class _QueueClient:
        def __init__(self) -> None:
            self.chat = SimpleNamespace(completions=_QueueCompletions())

        async def close(self) -> None:
            return None

    cfg = AppConfig(
        data_dir=tmp_path / "import-data",
        ai_base_url="https://fake.ai/v1",
        ai_api_key="sk-secret",
        ai_model="fake-model",
    )
    app = create_app(cfg, ai_client_factory=lambda **_: _QueueClient())
    client = TestClient(app)

    # 先创建 1 位成员「李靖」
    m1 = client.post("/api/members", json={"name": "李靖", "relation": "本人"}).json()
    pdf_bytes = _build_pdf_bytes("Checkup report text content")

    # 场景 A：自动匹配并新建记录
    res_a = client.post(
        "/api/ai/import",
        files=[("files", ("lijing-2026.pdf", pdf_bytes, "application/pdf"))],
    )
    assert res_a.status_code == 200
    body_a = res_a.json()
    assert body_a["status"] == "created"
    assert body_a["member_action"] == "matched"
    assert body_a["merged_into_existing"] is False
    assert body_a["record"]["member_id"] == m1["id"]
    assert body_a["record"]["visit_date"] == "2026-04-01"
    assert body_a["record"]["indicators"][0]["value_text"] == long_finding
    first_record_id = body_a["record"]["id"]

    # 场景 B：同人同日同医院自动合并
    res_b = client.post(
        "/api/ai/import",
        files=[("files", ("prescription-2026.pdf", pdf_bytes, "application/pdf"))],
    )
    assert res_b.status_code == 200
    body_b = res_b.json()
    assert body_b["status"] == "created"
    assert body_b["merged_into_existing"] is True
    assert body_b["record"]["id"] == first_record_id
    assert body_b["record"]["type"] == "report"
    assert len(body_b["record"]["attachments"]) == 2
    assert len(body_b["record"]["indicators"]) == 2
    assert "非那雄胺片" in (body_b["record"]["content"] or "")
    assert "处方" in body_b["record"]["tags"]

    # 场景 C：未建档新姓名默认 needs_member 且不建档不留孤儿附件
    uploads_dir = cfg.data_dir / "uploads"
    before_files = {p.name for p in uploads_dir.iterdir()}
    res_c = client.post(
        "/api/ai/import",
        files=[("files", ("wangfang-2026.pdf", pdf_bytes, "application/pdf"))],
    )
    assert res_c.status_code == 200
    body_c = res_c.json()
    assert body_c["status"] == "needs_member"
    assert body_c["member_action"] == "needs_selection"
    assert body_c["parsed"]["patient_name"] == "王芳"
    assert len(client.get("/api/members").json()) == 1
    assert {p.name for p in uploads_dir.iterdir()} == before_files

    # 场景 D：无姓名且仅 1 位成员也返回 needs_member 且清理附件
    res_d = client.post(
        "/api/ai/import",
        files=[("files", ("unknown.pdf", pdf_bytes, "application/pdf"))],
    )
    assert res_d.status_code == 200
    body_d = res_d.json()
    assert body_d["status"] == "needs_member"
    assert body_d["member_action"] == "needs_selection"
    assert body_d["record"] is None
    assert {p.name for p in uploads_dir.iterdir()} == before_files


def test_paired_trends_not_done_and_renormalize_idempotent(tmp_path: Path) -> None:
    cfg = AppConfig(data_dir=tmp_path / "renorm-data")
    client = TestClient(create_app(cfg))

    member = client.post("/api/members", json={"name": "王小明", "gender": "male"}).json()
    member_id = member["id"]

    # 直接在 DB 塞入未标准化的历史脏数据（含 -- 双连字符、尿检串台、血压复合、视力5分制、尿酸mg/dl、免做、发票金额）
    db = client.app.state.db  # type: ignore[attr-defined]
    with db.connect() as conn:
        conn.execute(
            "INSERT INTO medical_records (id, member_id, type, title, visit_date, tags) VALUES (?, ?, ?, ?, ?, ?)",
            (
                "r-legacy",
                member_id,
                "report",
                "2024历史体检",
                "2024-05-01",
                json.dumps(["体检报告"]),
            ),
        )
        conn.execute(
            "INSERT INTO medical_records (id, member_id, type, title, visit_date, tags) VALUES (?, ?, ?, ?, ?, ?)",
            ("r-2025", member_id, "report", "2025最新体检", "2025-05-01", json.dumps(["体检报告"])),
        )
        conn.execute(
            "INSERT INTO medical_records (id, member_id, type, title, visit_date, content, tags) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                "r-inv",
                member_id,
                "diagnosis",
                "医疗收费票据",
                "2025-06-01",
                "诊察费 50.00元",
                json.dumps(["发票"], ensure_ascii=False),
            ),
        )
        legacy_rows = [
            (
                "i1",
                "r-legacy",
                "血常规",
                "血小板计数",
                "血小板计数 (PLT)",
                "PLT",
                203.0,
                "203",
                "10^9/L",
                -350.0,
                125.0,
                "125--350",
                "high",
                "2024-05-01",
            ),
            (
                "i2",
                "r-legacy",
                "血糖",
                "葡萄糖",
                "空腹血糖 (GLU)",
                "GLU",
                None,
                "norm",
                None,
                None,
                None,
                "norm",
                "normal",
                "2024-05-01",
            ),
            (
                "i3",
                "r-legacy",
                "体格检查",
                "血压",
                "血压",
                None,
                None,
                "125/73",
                "mmHg",
                None,
                None,
                None,
                "abnormal",
                "2024-05-01",
            ),
            (
                "i4",
                "r-legacy",
                "眼科",
                "左眼视力",
                "左眼视力",
                None,
                4.9,
                "4.9",
                None,
                None,
                None,
                None,
                "normal",
                "2024-05-01",
            ),
            (
                "i5",
                "r-legacy",
                "眼科",
                "右眼视力",
                "右眼视力",
                None,
                5.0,
                "5.0",
                None,
                None,
                None,
                None,
                "normal",
                "2024-05-01",
            ),
            (
                "i6",
                "r-2025",
                "眼科",
                "左眼矫正视力",
                "左眼矫正视力",
                None,
                None,
                "免做",
                None,
                None,
                None,
                None,
                "normal",
                "2025-05-01",
            ),
            (
                "i7",
                "r-legacy",
                "肾功能",
                "尿酸",
                "尿酸 (UA)",
                "UA",
                4.2,
                "4.20",
                "mg/dl",
                2.61,
                7.19,
                "2.61-7.19",
                "normal",
                "2024-05-01",
            ),
            (
                "i8",
                "r-inv",
                "收费项目",
                "诊察费",
                "诊察费",
                None,
                50.0,
                "50.00",
                "元",
                None,
                None,
                None,
                "normal",
                "2025-06-01",
            ),
        ]
        for row in legacy_rows:
            conn.execute(
                """
                INSERT INTO checkup_indicators (
                    id, record_id, member_id, category, name, canonical_name, code,
                    value_num, value_text, unit, ref_low, ref_high, ref_range, status, measured_at,
                    raw_category, raw_name, raw_value_text, raw_unit, raw_ref_range
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    row[0],
                    row[1],
                    member_id,
                    row[2],
                    row[3],
                    row[4],
                    row[5],
                    row[6],
                    row[7],
                    row[8],
                    row[9],
                    row[10],
                    row[11],
                    row[12],
                    row[13],
                    row[2],
                    row[3],
                    row[7],
                    row[8],
                    row[11],
                ),
            )
        conn.commit()

    preview = client.post(
        "/api/indicators/renormalize/preview", json={"remove_invoice_items": True}
    ).json()
    assert preview["false_abnormal_fixed_count"] == 1
    assert preview["split_source_count"] == 1
    assert preview["split_output_count"] == 2
    assert preview["unit_converted_count"] >= 1
    assert preview["invoice_items_removed"] == 1

    applied = client.post(
        "/api/indicators/renormalize/apply", json={"remove_invoice_items": True}
    ).json()
    assert applied["invoice_items_removed"] == 1
    # 移除 1 条纯发票金额项 + 替换 1 条待拆分复合血压源行
    assert applied["deleted_count"] == 2
    assert applied["inserted_count"] == 2

    # 二次预览必须 100% 幂等（零变更）
    second = client.post(
        "/api/indicators/renormalize/preview", json={"remove_invoice_items": True}
    ).json()
    assert second["split_source_count"] == 0
    assert second["unit_converted_count"] == 0
    assert second["status_fixed_count"] == 0
    assert second["canonical_changed_count"] == 0
    assert second["category_fixed_count"] == 0
    assert second["invoice_items_removed"] == 0

    # 校验成员概览：左眼矫正视力 2025 为免做，概览仍优先回退展示 2024 的有效值 0.8
    summary = client.get(f"/api/members/{member_id}/indicators").json()
    assert summary["abnormal_count"] == 0
    items_by_name = {i["canonical_name"]: i for g in summary["groups"] for i in g["items"]}
    assert items_by_name["左眼矫正视力"]["value_num"] == 0.8
    assert items_by_name["左眼矫正视力"]["raw_value_text"] == "4.9"
    assert items_by_name["尿葡萄糖 (UGLU)"]["category"] == "尿常规"
    assert items_by_name["尿酸 (UA)"]["unit"] == "μmol/L"
    assert items_by_name["尿酸 (UA)"]["raw_unit"] == "mg/dl"

    # 校验发票正文完好
    inv_rec = client.get("/api/records/r-inv").json()
    assert inv_rec["content"] == "诊察费 50.00元"
    assert inv_rec["indicators"] == []

    # 校验血压与矫正视力趋势接口返回关联多序列 paired_series
    bp_trend = client.get(
        f"/api/members/{member_id}/indicators/trend",
        params={"name": "收缩压 (SBP)"},
    ).json()
    assert bp_trend["pair_group_title"] == "血压（收缩压 / 舒张压）"
    assert len(bp_trend["paired_series"]) == 2
    assert {s["short_label"] for s in bp_trend["paired_series"]} == {"收缩压", "舒张压"}

    va_trend = client.get(
        f"/api/members/{member_id}/indicators/trend",
        params={"name": "左眼矫正视力"},
    ).json()
    assert va_trend["pair_group_title"] == "矫正视力（左眼 / 右眼）"
    assert len(va_trend["paired_series"]) == 2
    assert {s["short_label"] for s in va_trend["paired_series"]} == {"左眼", "右眼"}

    # --- Review Round 1 契约回归验证 ---
    # 1. PUT /api/indicators/{dbp_id} 仅改备注时，不能把舒张压篡改为收缩压
    rec_legacy = client.get("/api/records/r-legacy").json()
    dbp_row = next(i for i in rec_legacy["indicators"] if i["canonical_code"] == "BP_DBP")
    upd_dbp_note = client.put(f"/api/indicators/{dbp_row['id']}", json={"notes": "复测确认"}).json()
    assert upd_dbp_note["canonical_code"] == "BP_DBP"
    assert upd_dbp_note["value_num"] == 73.0
    assert upd_dbp_note["value_text"] == "73"

    # 2. PUT /api/indicators/{dbp_id} 修改结果时，保持为舒张压而非退化为“血压”
    upd_dbp_val = client.put(f"/api/indicators/{dbp_row['id']}", json={"value_text": "85"}).json()
    assert upd_dbp_val["canonical_code"] == "BP_DBP"
    assert upd_dbp_val["value_num"] == 85.0
    assert upd_dbp_val["value_text"] == "85"

    # 3. PUT /api/indicators/{ua_id} 按已换算展示单位（μmol/L）改结果/参考范围，不被旧 raw_unit=mg/dl 二次乘 59.48
    ua_row = next(i for i in rec_legacy["indicators"] if i["canonical_code"] == "RENAL_UA")
    upd_ua = client.put(f"/api/indicators/{ua_row['id']}", json={"value_text": "300"}).json()
    assert upd_ua["unit"] == "μmol/L"
    assert upd_ua["value_num"] == 300.0
    upd_ua_ref = client.put(f"/api/indicators/{ua_row['id']}", json={"ref_range": "150-420"}).json()
    assert upd_ua_ref["ref_low"] == 150.0
    assert upd_ua_ref["ref_high"] == 420.0
    assert upd_ua_ref["status"] == "normal"

    # 4. PUT /api/indicators/{id} 改名为未知指标时不残留旧 raw_category，显式改大类会生效
    glu_created = client.post(
        "/api/indicators",
        json={"record_id": "r-2025", "name": "空腹血糖", "value_text": "5.4", "category": "血糖"},
    ).json()
    glu_cat = client.put(
        f"/api/indicators/{glu_created['id']}", json={"category": "电解质与生化"}
    ).json()
    assert glu_cat["category"] == "电解质与生化"
    renamed = client.put(
        f"/api/indicators/{glu_created['id']}", json={"name": "维生素D总量"}
    ).json()
    assert renamed["canonical_name"] == "维生素D总量"
    assert renamed["category"] == "其他"

    # 5. PUT /api/records/{id} 透传已拆分指标的 raw_* 与 source_group_id 不翻倍
    bp_before = [
        i
        for i in client.get("/api/records/r-legacy").json()["indicators"]
        if i["canonical_code"] in ("BP_SBP", "BP_DBP")
    ]
    assert len(bp_before) == 2
    reput = client.put(
        "/api/records/r-legacy",
        data={
            "indicators_json": json.dumps(
                [
                    {
                        "name": i["name"],
                        "canonical_name": i["canonical_name"],
                        "canonical_code": i["canonical_code"],
                        "code": i["code"],
                        "category": i["category"],
                        "value_type": i["value_type"],
                        "value_num": i["value_num"],
                        "value_text": i["value_text"],
                        "unit": i["unit"],
                        "ref_low": i["ref_low"],
                        "ref_high": i["ref_high"],
                        "ref_range": i["ref_range"],
                        "status": i["status"],
                        "measured_at": i["measured_at"],
                        "notes": i["notes"],
                        "raw_category": i["raw_category"],
                        "raw_name": i["raw_name"],
                        "raw_value_text": i["raw_value_text"],
                        "raw_unit": i["raw_unit"],
                        "raw_ref_range": i["raw_ref_range"],
                        "source_group_id": i["source_group_id"],
                    }
                    for i in client.get("/api/records/r-legacy").json()["indicators"]
                ],
                ensure_ascii=False,
            )
        },
    ).json()
    bp_after = [i for i in reput["indicators"] if i["canonical_code"] in ("BP_SBP", "BP_DBP")]
    assert len(bp_after) == 2

    # 6. POST /api/indicators 带未换算显式 value_num 时使用换算后值
    ua_new = client.post(
        "/api/indicators",
        json={
            "record_id": "r-2025",
            "name": "尿酸",
            "value_text": "4.20",
            "value_num": 4.2,
            "unit": "mg/dl",
            "raw_unit": "mg/dl",
            "ref_range": "2.61-7.19",
        },
    ).json()
    assert ua_new["unit"] == "μmol/L"
    assert ua_new["value_text"] == "249.8"
    assert ua_new["value_num"] == 249.8
    assert ua_new["status"] == "normal"

    # 7. record_tags 为 JSON "null" 时 renormalize preview 不崩溃
    with db.connect() as conn:
        conn.execute("UPDATE medical_records SET tags = 'null' WHERE id = 'r-2025'")
        conn.commit()
    assert client.post("/api/indicators/renormalize/preview").status_code == 200

    # 8. AI 新单据拆分出的血压经 persist_parsed_record 入库与自动合并均不翻倍
    from family_doctor.services.batch_importer import persist_parsed_record
    from family_doctor.services.indicator_normalizer import expand_and_normalize_indicator

    bp_parsed = [
        x.to_dict()
        for x in expand_and_normalize_indicator(name="血压", value_text="132/84", unit="mmHg")
    ]
    with db.connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        rec_bp, merged_bp = persist_parsed_record(
            conn,
            member_id=member_id,
            parsed={
                "type": "report",
                "title": "2026血压单",
                "hospital": "北京测试医院",
                "visit_date": "2026-01-10",
                "indicators": bp_parsed,
            },
            attachments=[],
            fallback_title="血压单",
            merge_same_visit=True,
        )
        assert merged_bp is False
        assert (
            len([i for i in rec_bp["indicators"] if i["canonical_code"] in ("BP_SBP", "BP_DBP")])
            == 2
        )
        # 同次就诊合并再传未拆分的血压 128/82，也只新增 2 行（总计 4 行）
        rec_bp2, merged_bp2 = persist_parsed_record(
            conn,
            member_id=member_id,
            parsed={
                "type": "examination",
                "title": "复测血压",
                "hospital": "北京测试医院",
                "visit_date": "2026-01-10",
                "indicators": [{"name": "血压", "value_text": "128/82", "unit": "mmHg"}],
            },
            attachments=[],
            fallback_title="复测",
            merge_same_visit=True,
        )
        assert merged_bp2 is True
        assert (
            len([i for i in rec_bp2["indicators"] if i["canonical_code"] in ("BP_SBP", "BP_DBP")])
            == 4
        )
        conn.commit()
