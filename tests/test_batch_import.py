"""批量历史单据异步 AI 导入队列与同次就诊跨类型合并集成测试。"""

from __future__ import annotations

import asyncio
import json
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from fastapi.testclient import TestClient

from family_doctor.app import create_app
from family_doctor.config import AppConfig
from family_doctor.database import Database
from family_doctor.services.batch_importer import BatchImportWorker
from family_doctor.services.file_storage import FileStorage
from family_doctor.services.settings_service import SettingsService

_PNG_BYTES = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf\xc0"
    b"\x00\x00\x03\x01\x01\x00\x18\xdd\x8d\xb0\x00\x00\x00\x00IEND\xaeB`\x82"
)


class _RoutedAIClient:
    """按调用顺序或图像数量返回预置结构化结果，便于验证并发与重试。"""

    def __init__(self, responses: list[dict[str, Any] | Exception]) -> None:
        self._responses = responses

    @property
    def chat(self) -> Any:
        responses = self._responses

        class _Completions:
            async def create(self, **_kwargs: Any) -> Any:
                item = responses.pop(0)
                if isinstance(item, Exception):
                    raise item
                return SimpleNamespace(
                    choices=[
                        SimpleNamespace(
                            finish_reason="stop",
                            message=SimpleNamespace(content=json.dumps(item, ensure_ascii=False)),
                        )
                    ]
                )

        return SimpleNamespace(completions=_Completions())

    async def close(self) -> None:
        return None


def _wait_batch_done(client: TestClient, batch_id: str, timeout: float = 5.0) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        detail = client.get(f"/api/ai/batches/{batch_id}").json()
        if detail["pending_count"] == 0 and detail["processing_count"] == 0:
            return detail
        time.sleep(0.05)
    raise AssertionError(f"Batch {batch_id} did not finish within {timeout}s")


def test_batch_import_cross_type_merge_assign_retry_and_cleanup(tmp_path: Path) -> None:
    responses: list[dict[str, Any] | Exception] = [
        # 1. 李靖 2025-03-12 协和 门诊病历
        {
            "type": "diagnosis",
            "patient_name": "李 靖",
            "title": "呼吸内科门诊病历",
            "hospital": "北京协和医院",
            "department": "呼吸内科",
            "doctor": "张医生",
            "visit_date": "2025-03-12",
            "ai_summary": "急性上呼吸道感染，对症治疗",
            "content": "咽部充血，建议多饮水休息",
            "indicators": [],
        },
        # 2. 李靖 2025/03/12 协和 处方
        {
            "type": "prescription",
            "patient_name": "李靖",
            "title": "门诊处方笺",
            "hospital": "中国医学科学院北京协和医院",
            "visit_date": "2025/03/12",
            "ai_summary": "开具止咳退热药物",
            "content": "复方甘草片 3片/次 每日三次",
            "indicators": [],
        },
        # 3. 李靖 2025年3月12日 协和 血常规检查单
        {
            "type": "examination",
            "patient_name": "姓名：李靖",
            "title": "血常规检验报告",
            "hospital": "北京协和医院",
            "visit_date": "2025年3月12日",
            "indicators": [
                {
                    "name": "白细胞计数",
                    "code": "WBC",
                    "value_text": "11.2",
                    "unit": "10^9/L",
                    "ref_range": "3.5-9.5",
                }
            ],
        },
        # 4. 王芳（未建档）病历
        {
            "type": "diagnosis",
            "patient_name": "王芳",
            "patient_gender": "女",
            "title": "皮肤科门诊病历",
            "hospital": "北京天坛医院",
            "visit_date": "2025-06-20",
            "content": "接触性皮炎",
            "indicators": [],
        },
        # 5. 王芳（未建档）同日同院处方
        {
            "type": "prescription",
            "patient_name": "王 芳",
            "title": "皮肤科处方",
            "hospital": "北京天坛医院",
            "visit_date": "2025-06-20",
            "content": "炉甘石洗剂 外用",
            "indicators": [],
        },
        # 6. 无姓名发票（同李靖 2025-03-12 协和）
        {
            "type": "diagnosis",
            "patient_name": None,
            "title": "医疗收费票据",
            "hospital": "北京协和医院",
            "visit_date": "2025-03-12",
            "content": "挂号费+检验费 合计 186.00 元",
            "indicators": [],
        },
        # 7. 第 7 张首次模拟失败
        RuntimeError("upstream temporary timeout"),
        # 8. 待丢弃的孤儿无姓名任务
        {
            "type": "examination",
            "patient_name": None,
            "title": "模糊单据",
            "indicators": [],
        },
    ]

    cfg = AppConfig(
        data_dir=tmp_path / "batch-data",
        ai_base_url="https://fake.ai/v1",
        ai_api_key="sk-batch-secret",
        ai_model="fake-vision",
    )
    app = create_app(cfg, ai_client_factory=lambda **_: _RoutedAIClient(responses))

    with TestClient(app) as client:
        # 仅预先创建「李靖」
        lijing = client.post("/api/members", json={"name": "李靖", "relation": "本人"}).json()

        # 使用单路并发便于严格按顺序对应响应，并验证批次 API
        app.state.batch_worker._max_concurrency = 1
        app.state.batch_worker._semaphore = asyncio.Semaphore(1)

        batch = client.post("/api/ai/batches", json={"merge_same_visit": True}).json()
        batch_id = batch["id"]

        upload_files = [("files", (f"doc-{i}.png", _PNG_BYTES, "image/png")) for i in range(1, 9)]
        # 混入 1 个不支持格式的文件，验证被拒绝但不阻塞其余 8 个文件
        upload_files.append(("files", ("bad.txt", b"hello", "text/plain")))

        up_res = client.post(f"/api/ai/batches/{batch_id}/files", files=upload_files)
        assert up_res.status_code == 200
        up_body = up_res.json()
        assert len(up_body["added_tasks"]) == 8
        assert len(up_body["rejected"]) == 1

        detail = _wait_batch_done(client, batch_id)
        assert detail["status"] == "completed"
        assert detail["completed_count"] == 3
        assert detail["merged_count"] == 2
        assert detail["needs_member_count"] == 4
        assert detail["failed_count"] == 1

        # 验证李靖的病历 + 处方 + 检查单已合并为 1 条记录
        lijing_records = client.get(f"/api/members/{lijing['id']}/records").json()
        assert len(lijing_records) == 1
        rec_detail = client.get(f"/api/records/{lijing_records[0]['id']}").json()
        assert rec_detail["type"] == "diagnosis"
        assert rec_detail["title"] == "呼吸内科门诊病历"
        assert len(rec_detail["attachments"]) == 3
        assert len(rec_detail["indicators"]) == 1
        assert "复方甘草片" in (rec_detail["content"] or "")
        assert {"诊断", "处方", "检查"}.issubset(set(rec_detail["tags"]))

        # 指派无姓名发票给李靖 → 自动合并成第 4 个附件
        invoice_task = [t for t in detail["tasks"] if t["record_title"] == "医疗收费票据"][0]
        assign_inv = client.post(
            f"/api/ai/batches/{batch_id}/tasks/{invoice_task['id']}/assign-member",
            json={"member_id": lijing["id"], "apply_to_same_name": False},
        )
        assert assign_inv.status_code == 200
        assert assign_inv.json()["assigned_count"] == 1
        rec_after_inv = client.get(f"/api/records/{lijing_records[0]['id']}").json()
        assert len(rec_after_inv["attachments"]) == 4
        assert "发票" in rec_after_inv["tags"]
        assert "186.00" in (rec_after_inv["content"] or "")

        # 对王芳的 2 张待指派任务一键新建「王芳」并全部归档合并
        wf_task = [t for t in detail["tasks"] if t["patient_name"] == "王芳"][0]
        assign_wf = client.post(
            f"/api/ai/batches/{batch_id}/tasks/{wf_task['id']}/assign-member",
            json={
                "new_member_name": "王芳",
                "new_member_gender": "female",
                "apply_to_same_name": True,
            },
        )
        assert assign_wf.status_code == 200
        assert assign_wf.json()["assigned_count"] == 2
        members = client.get("/api/members").json()
        wangfang = [m for m in members if m["name"] == "王芳"][0]
        wf_records = client.get(f"/api/members/{wangfang['id']}/records").json()
        assert len(wf_records) == 1
        assert len(wf_records[0]["attachments"]) == 2
        assert wf_records[0]["type"] == "diagnosis"

        # 丢弃孤儿模糊单据 → 物理文件被清理
        orphan_task = [t for t in detail["tasks"] if t["record_title"] == "模糊单据"][0]
        orphan_filename = orphan_task["attachment"]["filename"]
        uploads_dir = cfg.data_dir / "uploads"
        assert (uploads_dir / orphan_filename).is_file()
        del_task = client.delete(f"/api/ai/batches/{batch_id}/tasks/{orphan_task['id']}")
        assert del_task.status_code == 200
        assert not (uploads_dir / orphan_filename).exists()

        # 重试失败项 → 成功归入李靖
        responses.append(
            {
                "type": "examination",
                "patient_name": "李靖",
                "title": "重试后成功的化验单",
                "hospital": "北京协和医院",
                "visit_date": "2025-04-01",
                "indicators": [],
            }
        )
        failed_task = [t for t in detail["tasks"] if t["status"] == "failed"][0]
        retry_res = client.post(f"/api/ai/batches/{batch_id}/tasks/{failed_task['id']}/retry")
        assert retry_res.status_code == 200
        final_detail = _wait_batch_done(client, batch_id)
        assert final_detail["completed_count"] == 7
        assert final_detail["failed_count"] == 0
        assert final_detail["needs_member_count"] == 0

        # 删除已完成批次历史，已入库记录的磁盘附件必须保留
        kept_att = rec_after_inv["attachments"][0]["filename"]
        assert (uploads_dir / kept_att).is_file()
        del_batch = client.delete(f"/api/ai/batches/{batch_id}")
        assert del_batch.status_code == 200
        assert (uploads_dir / kept_att).is_file()
        assert client.get(f"/api/ai/batches/{batch_id}").status_code == 404


def test_batch_worker_recovers_stuck_processing_on_startup(tmp_path: Path) -> None:
    data_dir = tmp_path / "recover-data"
    db = Database(data_dir / "family-doctor.db")
    db.initialize()
    storage = FileStorage(data_dir / "uploads")
    att_file = storage.uploads_dir / "recover-1.png"
    att_file.write_bytes(_PNG_BYTES)
    att_json = json.dumps(
        {
            "id": "att1",
            "filename": "recover-1.png",
            "url": "/uploads/recover-1.png",
            "original_name": "recover-1.png",
            "mime_type": "image/png",
            "size": len(_PNG_BYTES),
            "kind": "image",
        }
    )

    with db.connect() as conn:
        conn.execute("INSERT INTO members (id, name) VALUES ('m1', '李靖')")
        conn.execute(
            "INSERT INTO import_batches (id, status, merge_same_visit, total_count) VALUES ('b1', 'processing', 1, 1)"
        )
        conn.execute(
            """
            INSERT INTO import_tasks (id, batch_id, original_name, attachment_json, status)
            VALUES ('t1', 'b1', 'recover-1.png', ?, 'processing')
            """,
            (att_json,),
        )
        conn.commit()

    cfg = AppConfig(
        data_dir=data_dir,
        ai_base_url="https://fake.ai/v1",
        ai_api_key="sk-secret",
        ai_model="fake-vision",
    )
    settings_svc = SettingsService(db, cfg)
    worker = BatchImportWorker(
        db,
        storage,
        settings_svc,
        ai_client_factory=lambda **_: _RoutedAIClient(
            [
                {
                    "type": "examination",
                    "patient_name": "李靖",
                    "title": "重启恢复单据",
                    "hospital": "协和医院",
                    "visit_date": "2025-07-01",
                    "indicators": [],
                }
            ]
        ),
        max_concurrency=1,
    )

    async def _run() -> None:
        await worker.start()
        try:
            assert await worker.wait_idle(timeout=5.0)
        finally:
            await worker.stop()

    asyncio.run(_run())

    with db.connect() as conn:
        task_row = conn.execute(
            "SELECT status, record_id FROM import_tasks WHERE id='t1'"
        ).fetchone()
        batch_row = conn.execute("SELECT status FROM import_batches WHERE id='b1'").fetchone()
        assert task_row["status"] == "completed"
        assert task_row["record_id"] is not None
        assert batch_row["status"] == "completed"
