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
    extract_json_object,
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
