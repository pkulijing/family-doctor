"""Round 1 review 发现问题的 TDD 回归测试。"""

from __future__ import annotations

import json
import math
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi.testclient import TestClient

from family_doctor.app import create_app
from family_doctor.config import AppConfig, load_config
from family_doctor.database import Database
from family_doctor.services.ai_parser import (
    AIParseError,
    AIRuntimeConfig,
    ParseInputFile,
    check_connection,
    parse_medical_files,
)
from family_doctor.services.file_storage import FileStorage
from family_doctor.services.indicator_normalizer import parse_numeric_value
from family_doctor.services.settings_service import SettingsService


class _StaticAIClient:
    def __init__(
        self, content: str, finish_reason: str = "stop", exc: Exception | None = None
    ) -> None:
        self._content = content
        self._finish_reason = finish_reason
        self._exc = exc

    @property
    def chat(self) -> Any:
        parent = self

        class _Completions:
            async def create(self, **kwargs: Any) -> Any:
                if parent._exc is not None:
                    raise parent._exc
                return SimpleNamespace(
                    choices=[
                        SimpleNamespace(
                            finish_reason=parent._finish_reason,
                            message=SimpleNamespace(content=parent._content),
                        )
                    ]
                )

        return SimpleNamespace(completions=_Completions())

    async def close(self) -> None:
        return None


def _make_client(tmp_path: Path, **cfg_kwargs: Any) -> TestClient:
    cfg = AppConfig(data_dir=tmp_path / "data", **cfg_kwargs)
    return TestClient(create_app(cfg))


def test_config_rejects_nan_inf_and_clamps_timeout(tmp_path: Path) -> None:
    missing = tmp_path / "missing.env"
    assert math.isfinite(
        load_config(env={"AI_TIMEOUT_SECONDS": "nan"}, env_file=missing).ai_timeout_seconds
    )
    assert math.isfinite(
        load_config(env={"AI_TIMEOUT_SECONDS": "inf"}, env_file=missing).ai_timeout_seconds
    )
    assert load_config(env={"AI_TIMEOUT_SECONDS": "2"}, env_file=missing).ai_timeout_seconds == 90.0
    assert (
        load_config(env={"AI_TIMEOUT_SECONDS": "1000"}, env_file=missing).ai_timeout_seconds == 90.0
    )


def test_parse_numeric_value_handles_arrows_and_rejects_blood_pressure_slash() -> None:
    assert parse_numeric_value("6.8 ↑") == 6.8
    assert parse_numeric_value("3.1↓") == 3.1
    assert parse_numeric_value("6.8*") == 6.8
    assert parse_numeric_value("120/80 mmHg") is None
    assert parse_numeric_value("1.5×10^9/L") is None


def test_sanitize_long_filename_preserves_extension(tmp_path: Path) -> None:
    storage = FileStorage(tmp_path / "uploads")
    att = storage.save_bytes(b"%PDF-1.4 ok", "a" * 210 + ".pdf", "application/pdf")
    assert att.kind == "pdf"
    assert att.original_name.endswith(".pdf")
    assert len(att.original_name) <= 200


@pytest.mark.anyio
async def test_ai_parser_handles_nulls_empty_json_content_filter_and_redacts_key(
    tmp_path: Path,
) -> None:
    img = tmp_path / "r.png"
    img.write_bytes(b"\x89PNG\r\n\x1a\n")
    secret = "sk-super-secret-token-7788"
    cfg = AIRuntimeConfig(base_url="https://ai.example/v1", api_key=secret, model="m1")
    inp = [ParseInputFile(path=img, original_name="r.png", kind="image", mime_type="image/png")]

    # null indicators & null value_text should not crash with 502
    res = await parse_medical_files(
        inp,
        cfg,
        client_factory=lambda **_: _StaticAIClient(
            json.dumps(
                {"type": "prescription", "title": "处方", "indicators": None}, ensure_ascii=False
            )
        ),
    )
    assert res.type == "prescription"
    assert res.indicators == []

    res_null_val = await parse_medical_files(
        inp,
        cfg,
        client_factory=lambda **_: _StaticAIClient(
            json.dumps(
                {"type": "report", "indicators": [{"name": "尿蛋白", "value_text": None}]},
                ensure_ascii=False,
            )
        ),
    )
    assert len(res_null_val.indicators) == 1
    assert res_null_val.indicators[0].value_text == ""

    # empty JSON object must fail rather than returning blank success
    with pytest.raises(AIParseError, match="未提取到有效"):
        await parse_medical_files(
            inp,
            cfg,
            client_factory=lambda **_: _StaticAIClient("{}"),
        )

    # content_filter must fail in both parse and check_connection
    with pytest.raises(AIParseError, match="过滤"):
        await parse_medical_files(
            inp,
            cfg,
            client_factory=lambda **_: _StaticAIClient(
                '{"type":"report","title":"ok"}', finish_reason="content_filter"
            ),
        )
    conn_cf = await check_connection(
        cfg,
        client_factory=lambda **_: _StaticAIClient("blocked", finish_reason="content_filter"),
    )
    assert conn_cf.ok is False

    # API key echoed in exception message must be redacted
    with pytest.raises(AIParseError) as exc_info:
        await parse_medical_files(
            inp,
            cfg,
            client_factory=lambda **_: _StaticAIClient("", exc=RuntimeError(f"bad key {secret}")),
        )
    assert secret not in str(exc_info.value)

    conn_err = await check_connection(
        cfg,
        client_factory=lambda **_: _StaticAIClient("", exc=RuntimeError(f"bad key {secret}")),
    )
    assert conn_err.ok is False
    assert secret not in conn_err.message


def test_indicator_partial_update_preserves_bounds_status_and_avoids_stale_code(
    tmp_path: Path,
) -> None:
    client = _make_client(tmp_path)
    m_id = client.post("/api/members", json={"name": "张三"}).json()["id"]
    r_id = client.post(
        "/api/records", data={"member_id": m_id, "type": "report", "title": "体检"}
    ).json()["id"]

    # 1. explicit ref_low/ref_high without ref_range preserved on notes update
    i1 = client.post(
        "/api/indicators",
        json={
            "record_id": r_id,
            "name": "自定义血糖",
            "value_text": "6.7",
            "ref_low": 3.9,
            "ref_high": 6.1,
        },
    ).json()
    assert i1["status"] == "high"
    i1_upd = client.put(f"/api/indicators/{i1['id']}", json={"notes": "待复查"}).json()
    assert i1_upd["ref_low"] == 3.9
    assert i1_upd["ref_high"] == 6.1
    assert i1_upd["status"] == "high"

    # 2. explicit status preserved on notes update
    i2 = client.post(
        "/api/indicators",
        json={"record_id": r_id, "name": "肝超声", "value_text": "待复查", "status": "abnormal"},
    ).json()
    i2_upd = client.put(f"/api/indicators/{i2['id']}", json={"notes": "3个月随访"}).json()
    assert i2_upd["status"] == "abnormal"

    # 3. explicit value_num preserved on notes update
    i3 = client.post(
        "/api/indicators",
        json={
            "record_id": r_id,
            "name": "尿微量白蛋白",
            "value_text": "约35",
            "value_num": 35.0,
            "ref_range": "<30",
        },
    ).json()
    i3_upd = client.put(f"/api/indicators/{i3['id']}", json={"notes": "晨尿"}).json()
    assert i3_upd["value_num"] == 35.0
    assert i3_upd["status"] == "high"

    # 4. renaming indicator to unknown name must not inherit old code/category
    i4 = client.post(
        "/api/indicators", json={"record_id": r_id, "name": "空腹血糖", "value_text": "5.4"}
    ).json()
    assert i4["canonical_name"] == "空腹血糖 (GLU)"
    i4_upd = client.put(f"/api/indicators/{i4['id']}", json={"name": "维生素D总量"}).json()
    assert i4_upd["canonical_name"] == "维生素D总量"
    assert i4_upd["code"] is None
    assert i4_upd["category"] == "其他"

    # 5. explicit null rejected with 400
    assert client.put(f"/api/indicators/{i4['id']}", json={"name": None}).status_code == 400
    assert client.put(f"/api/indicators/{i4['id']}", json={"value_text": None}).status_code == 400

    # 6. cross-member record_id mismatch rejected
    m2_id = client.post("/api/members", json={"name": "李四"}).json()["id"]
    mismatch = client.post(
        "/api/indicators",
        json={"record_id": r_id, "member_id": m2_id, "name": "ALT", "value_text": "20"},
    )
    assert mismatch.status_code == 400


def test_member_abnormal_count_matches_summary_and_null_guards_and_like_escape(
    tmp_path: Path,
) -> None:
    client = _make_client(tmp_path)
    # blank member name rejected
    assert client.post("/api/members", json={"name": "   "}).status_code == 400

    m_id = client.post("/api/members", json={"name": "王五"}).json()["id"]
    r_new = client.post(
        "/api/records",
        data={
            "member_id": m_id,
            "type": "report",
            "title": "新报告",
            "visit_date": "2026-04-01",
            "indicators_json": json.dumps(
                [{"name": "GLU", "value_text": "5.4", "ref_range": "3.9-6.1"}]
            ),
        },
    ).json()
    r_old = client.post(
        "/api/records",
        data={
            "member_id": m_id,
            "type": "report",
            "title": "旧报告",
            "indicators_json": json.dumps(
                [{"name": "GLU", "value_text": "6.7", "ref_range": "3.9-6.1"}]
            ),
        },
    ).json()
    client.put(f"/api/records/{r_old['id']}", data={"visit_date": "2025-05-01"})

    member_out = client.get(f"/api/members/{m_id}").json()
    summary_out = client.get(f"/api/members/{m_id}/indicators").json()
    assert member_out["abnormal_count"] == summary_out["abnormal_count"] == 0

    # visit_date change also syncs measured_at that matched old visit_date
    r_new_upd = client.put(f"/api/records/{r_new['id']}", data={"visit_date": "2026-05-15"}).json()
    assert r_new_upd["indicators"][0]["measured_at"] == "2026-05-15"

    # LIKE wildcard escaping: NEUT% should not match NEUT#
    client.post(
        "/api/indicators", json={"record_id": r_new["id"], "name": "NEUT%", "value_text": "60"}
    )
    client.post(
        "/api/indicators", json={"record_id": r_new["id"], "name": "NEUT#", "value_text": "4.0"}
    )
    hits = client.get("/api/indicators", params={"q": "NEUT%"}).json()
    assert [h["code"] for h in hits] == ["NEUT%"]

    # symptom / medication null & empty string guards
    sym = client.post("/api/symptoms", json={"member_id": m_id, "symptom": "咳嗽"}).json()
    assert client.put(f"/api/symptoms/{sym['id']}", json={"logged_at": None}).status_code == 400
    assert client.put(f"/api/symptoms/{sym['id']}", json={"symptom": None}).status_code == 400
    assert client.put(f"/api/symptoms/{sym['id']}", json={"body_parts": None}).status_code == 400

    med = client.post(
        "/api/medications", json={"member_id": m_id, "record_id": "", "name": "布洛芬"}
    ).json()
    assert med["record_id"] is None
    assert client.put(f"/api/medications/{med['id']}", json={"name": "  "}).status_code == 400
    assert client.put(f"/api/medications/{med['id']}", json={"is_active": None}).status_code == 400

    # double delete returns 404 on second call
    assert client.delete(f"/api/records/{r_old['id']}").status_code == 200
    assert client.delete(f"/api/records/{r_old['id']}").status_code == 404
    assert client.delete(f"/api/members/{m_id}").status_code == 200
    assert client.delete(f"/api/members/{m_id}").status_code == 404


def test_ai_test_refuses_sending_saved_key_to_changed_base_url_and_rejects_stale_mask(
    tmp_path: Path,
) -> None:
    db = Database(tmp_path / "data" / "family-doctor.db")
    db.initialize()
    cfg = AppConfig(
        data_dir=tmp_path / "data",
        ai_base_url="https://trusted.example/v1",
        ai_api_key="sk-trusted-9999",
        ai_model="m1",
    )
    svc = SettingsService(db, cfg)
    with pytest.raises(ValueError, match="脱敏"):
        svc.update_ai_settings(
            base_url="https://trusted.example/v1",
            api_key="sk-****1111",
            model="m1",
            vision_model="",
            timeout_seconds=60,
            max_pdf_pages=12,
            clear_api_key=False,
        )

    client = TestClient(create_app(cfg))
    res = client.post(
        "/api/ai/test",
        json={"base_url": "https://attacker.example/v1", "api_key": "sk-****9999", "model": "m1"},
    )
    assert res.status_code == 400
