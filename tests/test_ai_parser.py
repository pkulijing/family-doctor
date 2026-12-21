"""ai_parser 模块单元测试。"""

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pymupdf
import pytest

from family_doctor.services.ai_parser import (
    AIConfigurationError,
    AIParseError,
    AIRuntimeConfig,
    ParseInputFile,
    check_connection,
    departments_match,
    extract_json_object,
    hospitals_match,
    is_auxiliary_department,
    match_member_by_name,
    normalize_department_name,
    normalize_patient_gender,
    normalize_patient_name,
    normalize_visit_date,
    parse_medical_files,
)


class _FakeCompletions:
    def __init__(self, responses: list[SimpleNamespace | Exception]) -> None:
        self._responses = list(responses)
        self.calls: list[dict[str, Any]] = []

    async def create(self, **kwargs: Any) -> SimpleNamespace:
        self.calls.append(kwargs)
        item = self._responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


class _FakeClient:
    def __init__(self, responses: list[SimpleNamespace | Exception]) -> None:
        self.chat = SimpleNamespace(completions=_FakeCompletions(responses))

    async def close(self) -> None:
        return None


def _make_response(content: str, finish_reason: str = "stop") -> SimpleNamespace:
    return SimpleNamespace(
        choices=[
            SimpleNamespace(
                finish_reason=finish_reason,
                message=SimpleNamespace(content=content),
            )
        ]
    )


def _make_text_pdf(path: Path, body: str) -> None:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_textbox(pymupdf.Rect(50, 50, 550, 750), body)
    doc.save(path)
    doc.close()


def test_extract_json_object_supports_code_fence() -> None:
    raw = '好的，以下是识别结果：\n```json\n{"type": "report", "indicators": []}\n```\n完成。'
    assert extract_json_object(raw) == {"type": "report", "indicators": []}


def test_extract_json_object_invalid_raises() -> None:
    with pytest.raises(AIParseError):
        extract_json_object("这里没有任何JSON内容")


@pytest.mark.anyio
async def test_parse_requires_api_key_or_model(tmp_path: Path) -> None:
    img = tmp_path / "a.png"
    img.write_bytes(b"\x89PNG\r\n\x1a\n")
    cfg = AIRuntimeConfig(base_url="https://example.com/v1", api_key="", model="gpt-4o-mini")
    with pytest.raises(AIConfigurationError):
        await parse_medical_files(
            [ParseInputFile(path=img, original_name="a.png", kind="image", mime_type="image/png")],
            cfg,
        )


@pytest.mark.anyio
async def test_parse_text_pdf_chunks_and_merges_indicators(tmp_path: Path) -> None:
    pdf = tmp_path / "long.pdf"
    _make_text_pdf(pdf, "Checkup Report Hospital A GLU 6.8 mmol/L ALT 55 U/L " * 8)

    resp1 = _make_response(
        json.dumps(
            {
                "type": "report",
                "title": "2025年体检报告",
                "hospital": "协和医院",
                "visit_date": "2025-06-01",
                "ai_summary": "空腹血糖偏高",
                "content": "建议复查空腹血糖",
                "indicators": [
                    {
                        "name": "空腹血糖",
                        "code": "GLU",
                        "value_text": "6.8",
                        "unit": "mmol/L",
                        "ref_range": "3.9-6.1",
                    }
                ],
            },
            ensure_ascii=False,
        )
    )
    resp2 = _make_response(
        json.dumps(
            {
                "indicators": [
                    {
                        "name": "GLU",
                        "value_text": "6.8",
                        "unit": "mmol/L",
                        "ref_range": "3.9-6.1",
                    },
                    {
                        "name": "谷丙转氨酶",
                        "value_text": "55",
                        "unit": "U/L",
                        "ref_range": "9-50",
                    },
                ]
            },
            ensure_ascii=False,
        ),
        finish_reason="length",
    )
    fake_client = _FakeClient([resp1, resp2])
    cfg = AIRuntimeConfig(
        base_url="https://example.com/v1",
        api_key="sk-test",
        model="gpt-4o-mini",
    )

    result = await parse_medical_files(
        [ParseInputFile(path=pdf, original_name="long.pdf", kind="pdf")],
        cfg,
        client_factory=lambda **_: fake_client,
        text_chunk_size=280,
    )
    assert len(fake_client.chat.completions.calls) >= 2
    assert result.type == "report"
    assert result.hospital == "协和医院"
    assert result.visit_date == "2025-06-01"
    # GLU 去重后保留 2 项指标
    assert len(result.indicators) == 2
    statuses = {ind.canonical_name: ind.status for ind in result.indicators}
    assert statuses["空腹血糖 (GLU)"] == "high"
    assert statuses["丙氨酸氨基转移酶 (ALT)"] == "high"
    assert any("长度截断" in w for w in result.warnings)


@pytest.mark.anyio
async def test_parse_images_uses_vision_model(tmp_path: Path) -> None:
    img = tmp_path / "sheet.jpg"
    img.write_bytes(b"\xff\xd8\xff\xe0fakejpeg")
    fake_client = _FakeClient(
        [
            _make_response(
                json.dumps(
                    {
                        "type": "examination",
                        "title": "血脂化验单",
                        "indicators": [
                            {
                                "name": "总胆固醇",
                                "value_text": "5.8",
                                "unit": "mmol/L",
                                "ref_range": "<5.2",
                            }
                        ],
                    },
                    ensure_ascii=False,
                )
            )
        ]
    )
    cfg = AIRuntimeConfig(
        base_url="https://example.com/v1",
        api_key="sk-test",
        model="text-model",
        vision_model="vision-model",
    )

    result = await parse_medical_files(
        [ParseInputFile(path=img, original_name="sheet.jpg", kind="image", mime_type="image/jpeg")],
        cfg,
        client_factory=lambda **_: fake_client,
    )
    call = fake_client.chat.completions.calls[0]
    assert call["model"] == "vision-model"
    assert result.indicators[0].status == "high"


@pytest.mark.anyio
async def test_check_connection_success_and_failure() -> None:
    cfg = AIRuntimeConfig(base_url="https://example.com/v1", api_key="sk-test", model="m1")
    ok_client = _FakeClient([_make_response("ok")])
    ok_res = await check_connection(cfg, client_factory=lambda **_: ok_client)
    assert ok_res.ok is True
    assert ok_res.latency_ms >= 0

    fail_client = _FakeClient([RuntimeError("connection refused")])
    fail_res = await check_connection(cfg, client_factory=lambda **_: fail_client)
    assert fail_res.ok is False
    assert "connection refused" in fail_res.message


def test_normalize_patient_name_and_gender_and_match() -> None:
    assert normalize_patient_name("李 靖") == "李靖"
    assert normalize_patient_name("姓名：李 靖") == "李靖"
    assert normalize_patient_name("受检人: 张三") == "张三"
    assert normalize_patient_name("John Doe") == "John Doe"
    assert normalize_patient_name("未知") is None
    assert normalize_patient_name("本人") is None
    assert normalize_patient_name("  ") is None

    assert normalize_patient_gender("男") == "male"
    assert normalize_patient_gender("FEMALE") == "female"
    assert normalize_patient_gender("未知") is None

    members = [{"id": "m1", "name": "李靖"}, {"id": "m2", "name": "王芳"}]
    assert match_member_by_name(members, "李 靖") == members[0]
    assert match_member_by_name(members, "姓名：王芳") == members[1]
    assert match_member_by_name(members, "赵六") is None


@pytest.mark.anyio
async def test_parse_extracts_patient_name_gender_and_long_value(tmp_path: Path) -> None:
    img = tmp_path / "report.png"
    img.write_bytes(b"\x89PNG\r\n\x1a\n")
    long_text = "前列腺形态大小正常，轮廓光整，实质回声不均匀。" * 15
    assert len(long_text) > 250
    fake_client = _FakeClient(
        [
            _make_response(
                json.dumps(
                    {
                        "type": "report",
                        "patient_name": "姓名：李 靖",
                        "patient_gender": "男",
                        "title": "2026年度体检报告",
                        "indicators": [
                            {
                                "name": "前列腺彩超",
                                "value_text": long_text,
                                "status": "abnormal",
                            }
                        ],
                    },
                    ensure_ascii=False,
                )
            )
        ]
    )
    cfg = AIRuntimeConfig(base_url="https://example.com/v1", api_key="sk-test", model="m1")
    result = await parse_medical_files(
        [ParseInputFile(path=img, original_name="report.png", kind="image", mime_type="image/png")],
        cfg,
        client_factory=lambda **_: fake_client,
    )
    assert result.patient_name == "李靖"
    assert result.patient_gender == "male"
    assert result.indicators[0].value_text == long_text
    assert len(result.indicators[0].value_text) > 250


def test_normalize_visit_date_and_hospitals_match() -> None:
    assert normalize_visit_date("2025年4月5日") == "2025-04-05"
    assert normalize_visit_date("2025/04/05 14:30:00") == "2025-04-05"
    assert normalize_visit_date("2025.4.5") == "2025-04-05"
    assert normalize_visit_date("2025-02-30") is None
    assert normalize_visit_date("无效日期") is None

    assert hospitals_match("北京协和医院", "中国医学科学院北京协和医院") is True
    assert hospitals_match("北京大学第一医院（西城院区）", "北京大学第一医院(西城院区)") is True
    assert hospitals_match("北京协和医院", "北京天坛医院") is False
    assert hospitals_match("人民医院", "北京市人民医院") is False
    assert hospitals_match("未知", "北京协和医院") is False


def test_department_normalization_and_matching() -> None:
    assert normalize_department_name("呼吸内科门诊") == "呼吸内科"
    assert normalize_department_name("皮肤科（专家门诊）") == "皮肤科"
    assert is_auxiliary_department("医学影像科") is True
    assert is_auxiliary_department("检验中心") is True
    assert is_auxiliary_department("呼吸内科") is False

    assert departments_match("呼吸内科门诊", "呼吸内科") is True
    assert departments_match("呼吸内科", "呼吸内科住院部") is True
    assert departments_match("皮肤科", "口腔科") is False
    assert departments_match("检验科", "医学检验科") is False


@pytest.mark.anyio
async def test_parse_invoice_keeps_content_and_excludes_indicators(tmp_path: Path) -> None:
    img = tmp_path / "invoice.png"
    img.write_bytes(b"\x89PNG\r\n\x1a\n")
    fake_client = _FakeClient(
        [
            _make_response(
                json.dumps(
                    {
                        "type": "diagnosis",
                        "is_invoice": True,
                        "title": "医疗收费票据（门诊诊察费）",
                        "hospital": "北京大学口腔医院天竺门诊部",
                        "visit_date": "2026-11-01",
                        "content": "诊察费 20.00元；金额合计：20.00元",
                        "indicators": [
                            {
                                "name": "诊察费",
                                "category": "收费项目",
                                "value_text": "20.00",
                                "unit": "元",
                            }
                        ],
                    },
                    ensure_ascii=False,
                )
            )
        ]
    )
    cfg = AIRuntimeConfig(base_url="https://example.com/v1", api_key="sk-test", model="m1")
    result = await parse_medical_files(
        [
            ParseInputFile(
                path=img, original_name="invoice.png", kind="image", mime_type="image/png"
            )
        ],
        cfg,
        client_factory=lambda **_: fake_client,
    )
    assert "20.00元" in (result.content or "")
    assert result.indicators == []


@pytest.mark.anyio
async def test_parse_dedupes_same_numeric_with_extra_detail(tmp_path: Path) -> None:
    img = tmp_path / "cornea.png"
    img.write_bytes(b"\x89PNG\r\n\x1a\n")
    fake_client = _FakeClient(
        [
            _make_response(
                json.dumps(
                    {
                        "type": "examination",
                        "title": "角膜地形图",
                        "indicators": [
                            {
                                "name": "右眼前表面最大曲率",
                                "category": "角膜曲率",
                                "value_text": "47.50",
                                "unit": "D",
                            },
                            {
                                "name": "右眼前表面最大曲率",
                                "category": "角膜曲率",
                                "value_text": "47.50 (7.11 mm)",
                                "unit": "D",
                            },
                        ],
                    },
                    ensure_ascii=False,
                )
            )
        ]
    )
    cfg = AIRuntimeConfig(base_url="https://example.com/v1", api_key="sk-test", model="m1")
    result = await parse_medical_files(
        [ParseInputFile(path=img, original_name="cornea.png", kind="image", mime_type="image/png")],
        cfg,
        client_factory=lambda **_: fake_client,
    )
    assert len(result.indicators) == 1
    assert result.indicators[0].value_text == "47.50 (7.11 mm)"


@pytest.mark.anyio
async def test_parse_diagnosis_filters_acute_signs_but_keeps_objective_metrics(
    tmp_path: Path,
) -> None:
    img = tmp_path / "clinic.png"
    img.write_bytes(b"\x89PNG\r\n\x1a\n")
    fake_client = _FakeClient(
        [
            _make_response(
                json.dumps(
                    {
                        "type": "diagnosis",
                        "title": "急诊/眼科门诊病历",
                        "content": "左胁腹压痛(+), 胸廓挤压征(+); 右眼矫正视力 0.8; 右眼眼压 15 mmHg",
                        "indicators": [
                            {"name": "左胁腹压痛", "value_text": "阳性", "status": "abnormal"},
                            {"name": "胸廓挤压征", "value_text": "阳性", "status": "abnormal"},
                            {"name": "既往史", "value_text": "无高血压", "status": "normal"},
                            {"name": "右眼矫正视力", "value_text": "0.8", "status": "normal"},
                            {"name": "右眼眼压", "value_text": "15", "unit": "mmHg"},
                            {"name": "角膜", "value_text": "透明", "status": "normal"},
                        ],
                    },
                    ensure_ascii=False,
                )
            )
        ]
    )
    cfg = AIRuntimeConfig(base_url="https://example.com/v1", api_key="sk-test", model="m1")
    result = await parse_medical_files(
        [ParseInputFile(path=img, original_name="clinic.png", kind="image", mime_type="image/png")],
        cfg,
        client_factory=lambda **_: fake_client,
    )
    names = [i.canonical_name for i in result.indicators]
    assert names == ["右眼矫正视力", "右眼眼压", "角膜"]
