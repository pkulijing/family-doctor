"""兼容 OpenAI 协议的体检报告 / 就诊单据 AI 解析服务。"""

from __future__ import annotations

import asyncio
import base64
import json
import mimetypes
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from openai import AsyncOpenAI
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from family_doctor.services.indicator_normalizer import (
    evaluate_indicator_status,
    normalize_indicator_name,
    parse_numeric_value,
    parse_reference_range,
)
from family_doctor.services.pdf_service import PdfProcessingError, extract_pdf_content

_DEFAULT_CHUNK_SIZE = 16000
_IMAGES_PER_BATCH = 4
_MAX_TEXT_CHUNKS = 12
_MAX_VISION_IMAGES = 24
_CODE_FENCE_RE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL | re.IGNORECASE)
_VALID_RECORD_TYPES = frozenset({"report", "diagnosis", "examination", "prescription", "symptom"})

_SYSTEM_PROMPT = (
    "你是专业的中文医疗单据与体检报告结构化提取助手。"
    "请严格依据输入内容提取信息，不要编造未出现的数值或结论。"
    "仅输出一个合法 JSON 对象，字段如下：\n"
    "{\n"
    '  "type": "report | diagnosis | examination | prescription | symptom",\n'
    '  "title": "简要标题，如 2026年度体检报告",\n'
    '  "hospital": "医院或体检机构名称",\n'
    '  "department": "科室",\n'
    '  "doctor": "医生姓名",\n'
    '  "visit_date": "YYYY-MM-DD",\n'
    '  "ai_summary": "重点结论、异常项与建议摘要（2-4句）",\n'
    '  "content": "关键诊疗信息或检查结论",\n'
    '  "indicators": [\n'
    "    {\n"
    '      "name": "指标名称",\n'
    '      "code": "英文缩写（可选）",\n'
    '      "category": "检查大类（可选）",\n'
    '      "value_text": "原始结果文本，如 5.4 或 阴性",\n'
    '      "unit": "单位（可选）",\n'
    '      "ref_range": "参考范围原文，如 3.9-6.1 或 <5.2（可选）",\n'
    '      "status": "normal | high | low | abnormal（可选）",\n'
    '      "notes": "异常说明（可选）"\n'
    "    }\n"
    "  ]\n"
    "}"
)


class AIConfigurationError(ValueError):
    """AI 接口尚未配置完整。"""


class AIParseError(RuntimeError):
    """AI 调用或结构化输出解析失败。"""


@dataclass(frozen=True)
class AIRuntimeConfig:
    """运行期生效的 AI 配置（DB 设置优先于环境变量）。"""

    base_url: str = ""
    api_key: str = ""
    model: str = ""
    vision_model: str = ""
    timeout_seconds: float = 90.0
    max_pdf_pages: int = 12


@dataclass(frozen=True)
class ParseInputFile:
    """待识别的文件输入。"""

    path: Path
    original_name: str
    kind: Literal["image", "pdf"]
    mime_type: str = ""


def _redact_secret(text: str, secret: str) -> str:
    if not secret:
        return text
    return text.replace(secret, "***")


class _RawIndicator(BaseModel):
    model_config = ConfigDict(extra="ignore")

    name: str
    code: str | None = None
    category: str | None = None
    value_text: str | int | float | None = ""
    unit: str | None = None
    ref_range: str | None = None
    status: str | None = None
    notes: str | None = None

    @field_validator("value_text", mode="before")
    @classmethod
    def _coerce_null_value_text(cls, value: Any) -> Any:
        return "" if value is None else value


class _RawParsePayload(BaseModel):
    model_config = ConfigDict(extra="ignore")

    type: str | None = None
    title: str | None = None
    hospital: str | None = None
    department: str | None = None
    doctor: str | None = None
    visit_date: str | None = None
    ai_summary: str | None = None
    content: str | None = None
    indicators: list[_RawIndicator] = Field(default_factory=list)

    @field_validator("indicators", mode="before")
    @classmethod
    def _coerce_null_indicators(cls, value: Any) -> Any:
        return [] if value is None else value

    def has_business_content(self) -> bool:
        return bool(
            self.indicators
            or any(
                isinstance(val, str) and val.strip()
                for val in (
                    self.title,
                    self.hospital,
                    self.department,
                    self.doctor,
                    self.visit_date,
                    self.ai_summary,
                    self.content,
                )
            )
        )


@dataclass
class ParsedIndicator:
    """归一化后的结构化指标。"""

    category: str
    name: str
    canonical_name: str
    code: str | None
    value_num: float | None
    value_text: str
    unit: str | None
    ref_low: float | None
    ref_high: float | None
    ref_range: str | None
    status: str
    notes: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "category": self.category,
            "name": self.name,
            "canonical_name": self.canonical_name,
            "code": self.code,
            "value_num": self.value_num,
            "value_text": self.value_text,
            "unit": self.unit,
            "ref_low": self.ref_low,
            "ref_high": self.ref_high,
            "ref_range": self.ref_range,
            "status": self.status,
            "notes": self.notes,
        }


@dataclass
class AIParseResult:
    """AI 解析后的聚合结果。"""

    type: str = "report"
    title: str | None = None
    hospital: str | None = None
    department: str | None = None
    doctor: str | None = None
    visit_date: str | None = None
    ai_summary: str | None = None
    content: str | None = None
    ocr_raw: str = ""
    indicators: list[ParsedIndicator] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": self.type,
            "title": self.title,
            "hospital": self.hospital,
            "department": self.department,
            "doctor": self.doctor,
            "visit_date": self.visit_date,
            "ai_summary": self.ai_summary,
            "content": self.content,
            "ocr_raw": self.ocr_raw,
            "indicators": [ind.to_dict() for ind in self.indicators],
            "warnings": self.warnings,
        }


@dataclass(frozen=True)
class AITestResult:
    """AI 连通性测试结果。"""

    ok: bool
    message: str
    latency_ms: int
    model: str


def extract_json_object(raw_text: str) -> dict[str, Any]:
    """容错提取 JSON 对象，支持 Markdown 代码围栏与前后说明文字。"""
    text = (raw_text or "").strip()
    if not text:
        raise AIParseError("模型返回为空，无法提取 JSON")

    candidates = [text]
    for match in _CODE_FENCE_RE.finditer(text):
        candidates.insert(0, match.group(1).strip())

    first_brace = text.find("{")
    last_brace = text.rfind("}")
    if first_brace != -1 and last_brace > first_brace:
        candidates.append(text[first_brace : last_brace + 1])

    for candidate in candidates:
        try:
            parsed = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if isinstance(parsed, dict):
            return parsed

    raise AIParseError("模型输出不包含合法的 JSON 对象")


def _split_text_chunks(text: str, chunk_size: int) -> list[str]:
    limit = max(200, chunk_size)
    cleaned = text.strip()
    if len(cleaned) <= limit:
        return [cleaned]
    chunks: list[str] = []
    start = 0
    while start < len(cleaned):
        end = min(start + limit, len(cleaned))
        if end < len(cleaned):
            newline_pos = cleaned.rfind("\n", start + limit // 2, end)
            if newline_pos != -1:
                end = newline_pos
        part = cleaned[start:end].strip()
        if part:
            chunks.append(part)
        start = end
    return chunks


def _validate_config(cfg: AIRuntimeConfig) -> None:
    if not cfg.base_url.strip():
        raise AIConfigurationError("未配置 AI_BASE_URL，请先在系统设置中填写接口地址")
    if not cfg.model.strip():
        raise AIConfigurationError("未配置 AI_MODEL，请先在系统设置中填写模型名称")
    if not cfg.api_key.strip():
        raise AIConfigurationError("未配置 AI_API_KEY，请先在系统设置中填写 API Key")


def _default_client_factory(
    *,
    api_key: str,
    base_url: str,
    timeout: float,
    max_retries: int,
) -> AsyncOpenAI:
    return AsyncOpenAI(
        api_key=api_key,
        base_url=base_url,
        timeout=timeout,
        max_retries=max_retries,
    )


def _normalize_raw_indicator(raw: _RawIndicator) -> ParsedIndicator | None:
    raw_name = raw.name.strip()
    if not raw_name:
        return None
    val_text = str(raw.value_text).strip()
    canonical_name, normalized_code, inferred_category = normalize_indicator_name(
        raw_name, raw.code
    )
    value_num = parse_numeric_value(val_text)
    ref_range = raw.ref_range.strip() if raw.ref_range and raw.ref_range.strip() else None
    ref_low, ref_high = parse_reference_range(ref_range)
    status = evaluate_indicator_status(value_num, val_text, ref_low, ref_high, raw.status)
    category = (
        inferred_category
        if inferred_category != "其他"
        else (raw.category or "其他").strip() or "其他"
    )
    return ParsedIndicator(
        category=category,
        name=raw_name,
        canonical_name=canonical_name,
        code=normalized_code,
        value_num=value_num,
        value_text=val_text,
        unit=raw.unit.strip() if raw.unit and raw.unit.strip() else None,
        ref_low=ref_low,
        ref_high=ref_high,
        ref_range=ref_range,
        status=status,
        notes=raw.notes.strip() if raw.notes and raw.notes.strip() else None,
    )


def _merge_payload(
    target: AIParseResult, payload: _RawParsePayload, seen_keys: dict[tuple[str, str, str], int]
) -> None:
    if payload.type and payload.type.strip() in _VALID_RECORD_TYPES and target.type == "report":
        target.type = payload.type.strip()
    for field_name in (
        "title",
        "hospital",
        "department",
        "doctor",
        "visit_date",
        "ai_summary",
        "content",
    ):
        incoming = getattr(payload, field_name)
        if (
            incoming
            and isinstance(incoming, str)
            and incoming.strip()
            and not getattr(target, field_name)
        ):
            setattr(target, field_name, incoming.strip())

    for raw_ind in payload.indicators:
        normalized = _normalize_raw_indicator(raw_ind)
        if normalized is None:
            continue
        dedupe_key = (
            normalized.canonical_name.lower(),
            normalized.value_text.lower(),
            (normalized.unit or "").lower(),
        )
        if dedupe_key in seen_keys:
            existing_idx = seen_keys[dedupe_key]
            existing = target.indicators[existing_idx]
            if not existing.ref_range and normalized.ref_range:
                target.indicators[existing_idx] = normalized
            continue
        seen_keys[dedupe_key] = len(target.indicators)
        target.indicators.append(normalized)


def _extract_message_content(response: Any) -> tuple[str, str | None]:
    choices = getattr(response, "choices", None)
    if not choices:
        raise AIParseError("模型响应缺少 choices 字段")
    first = choices[0]
    finish_reason = getattr(first, "finish_reason", None)
    message = getattr(first, "message", None)
    content = getattr(message, "content", None)
    if isinstance(content, list):
        parts = [
            item.get("text", "") if isinstance(item, dict) else str(getattr(item, "text", ""))
            for item in content
        ]
        text = "".join(parts).strip()
    else:
        text = (content or "").strip()
    if not text:
        raise AIParseError("模型返回正文为空")
    return text, finish_reason


async def _invoke_model(
    client: Any,
    *,
    model: str,
    user_content: str | list[dict[str, Any]],
) -> tuple[_RawParsePayload, str, str | None]:
    response = await client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": _SYSTEM_PROMPT},
            {"role": "user", "content": user_content},
        ],
        temperature=0.1,
    )
    raw_text, finish_reason = _extract_message_content(response)
    if finish_reason == "content_filter":
        raise AIParseError("模型输出被安全策略过滤，无法提取结构化结果")
    data = extract_json_object(raw_text)
    try:
        payload = _RawParsePayload.model_validate(data)
    except ValidationError as exc:
        raise AIParseError(f"模型 JSON 结构校验失败：{exc}") from exc
    if not payload.has_business_content():
        raise AIParseError("模型未提取到有效业务字段或指标")
    return payload, raw_text, finish_reason


async def parse_medical_files(
    files: list[ParseInputFile],
    runtime_cfg: AIRuntimeConfig,
    *,
    client_factory: Callable[..., Any] | None = None,
    text_chunk_size: int = _DEFAULT_CHUNK_SIZE,
) -> AIParseResult:
    """解析一份或多份医疗附件（图片或 PDF）并聚合为结构化记录。"""
    if not files:
        raise AIParseError("没有可解析的附件")
    _validate_config(runtime_cfg)

    result = AIParseResult()
    seen_keys: dict[tuple[str, str, str], int] = {}
    raw_outputs: list[str] = []
    text_blocks: list[str] = []
    vision_images: list[tuple[str, bytes]] = []

    for item in files:
        if item.kind == "pdf":
            try:
                extracted = await asyncio.to_thread(
                    extract_pdf_content,
                    item.path,
                    max_vision_pages=runtime_cfg.max_pdf_pages,
                )
            except PdfProcessingError as exc:
                result.warnings.append(f"PDF《{item.original_name}》预处理失败：{exc}")
                continue
            if extracted.mode == "text":
                text_blocks.append(f"文件：{item.original_name}\n{extracted.text}")
            else:
                if extracted.truncated:
                    result.warnings.append(
                        f"扫描 PDF《{item.original_name}》共 {extracted.page_count} 页，仅解析前 {extracted.rendered_pages} 页，请人工核对后续页面。"
                    )
                for img_bytes in extracted.images:
                    vision_images.append(("image/png", img_bytes))
        else:
            try:
                img_bytes = await asyncio.to_thread(item.path.read_bytes)
            except FileNotFoundError:
                result.warnings.append(f"图片《{item.original_name}》不存在，已跳过。")
                continue
            mime = item.mime_type or mimetypes.guess_type(item.original_name)[0] or "image/jpeg"
            vision_images.append((mime, img_bytes))

    if len(vision_images) > _MAX_VISION_IMAGES:
        result.warnings.append(
            f"本次待识别图片共 {len(vision_images)} 张，仅解析前 {_MAX_VISION_IMAGES} 张，请分批识别或人工补录。"
        )
        vision_images = vision_images[:_MAX_VISION_IMAGES]

    if not text_blocks and not vision_images:
        raise AIParseError("所有附件均未能提取出可解析内容")

    all_chunks: list[str] = []
    for block in text_blocks:
        all_chunks.extend(_split_text_chunks(block, text_chunk_size))
    if len(all_chunks) > _MAX_TEXT_CHUNKS:
        result.warnings.append(
            f"文档文本共拆分 {len(all_chunks)} 段，仅解析前 {_MAX_TEXT_CHUNKS} 段，请人工核对后续内容。"
        )
        all_chunks = all_chunks[:_MAX_TEXT_CHUNKS]

    factory = client_factory or _default_client_factory
    client = factory(
        api_key=runtime_cfg.api_key,
        base_url=runtime_cfg.base_url,
        timeout=runtime_cfg.timeout_seconds,
        max_retries=1,
    )
    total_budget = min(max(runtime_cfg.timeout_seconds * 2.0, 120.0), 300.0)

    try:
        async with asyncio.timeout(total_budget):
            for idx, chunk in enumerate(all_chunks, start=1):
                prompt = f"以下是体检/医疗文档的第 {idx} 段文本，请提取 JSON：\n\n{chunk}"
                payload, raw_text, finish_reason = await _invoke_model(
                    client,
                    model=runtime_cfg.model,
                    user_content=prompt,
                )
                raw_outputs.append(raw_text)
                _merge_payload(result, payload, seen_keys)
                if finish_reason == "length":
                    result.warnings.append("模型输出因长度截断，请人工核对指标完整性。")

            vision_model = runtime_cfg.vision_model.strip() or runtime_cfg.model
            for start in range(0, len(vision_images), _IMAGES_PER_BATCH):
                batch = vision_images[start : start + _IMAGES_PER_BATCH]
                content_parts: list[dict[str, Any]] = [
                    {
                        "type": "text",
                        "text": f"以下是医疗单据图片（第 {start + 1}-{start + len(batch)} 张），请提取结构化 JSON。",
                    }
                ]
                for mime, img_bytes in batch:
                    b64 = base64.b64encode(img_bytes).decode("ascii")
                    content_parts.append(
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:{mime};base64,{b64}"},
                        }
                    )
                payload, raw_text, finish_reason = await _invoke_model(
                    client,
                    model=vision_model,
                    user_content=content_parts,
                )
                raw_outputs.append(raw_text)
                _merge_payload(result, payload, seen_keys)
                if finish_reason == "length":
                    result.warnings.append("模型输出因长度截断，请人工核对指标完整性。")
    except (AIConfigurationError, AIParseError):
        raise
    except TimeoutError as exc:
        raise AIParseError(
            f"AI 解析超出总耗时预算（{int(total_budget)}s），请拆分附件后重试"
        ) from exc
    except Exception as exc:
        safe_msg = _redact_secret(str(exc), runtime_cfg.api_key)
        raise AIParseError(f"AI 接口调用失败：{safe_msg}") from exc
    finally:
        close_fn = getattr(client, "close", None)
        if callable(close_fn):
            await close_fn()

    result.ocr_raw = "\n\n".join(raw_outputs)
    return result


async def check_connection(
    runtime_cfg: AIRuntimeConfig,
    *,
    client_factory: Callable[..., Any] | None = None,
) -> AITestResult:
    """使用短超时与零重试探测当前 AI 接口连通性。"""
    _validate_config(runtime_cfg)
    factory = client_factory or _default_client_factory
    client = factory(
        api_key=runtime_cfg.api_key,
        base_url=runtime_cfg.base_url,
        timeout=min(runtime_cfg.timeout_seconds, 15.0),
        max_retries=0,
    )
    started = time.monotonic()
    try:
        response = await client.chat.completions.create(
            model=runtime_cfg.model,
            messages=[{"role": "user", "content": "请回复 OK"}],
            max_tokens=16,
            temperature=0,
        )
        text, finish_reason = _extract_message_content(response)
        latency_ms = int((time.monotonic() - started) * 1000)
        if finish_reason == "content_filter":
            return AITestResult(
                ok=False,
                message="连接失败：模型响应被安全策略过滤",
                latency_ms=latency_ms,
                model=runtime_cfg.model,
            )
        return AITestResult(
            ok=True,
            message=f"连接成功，模型响应：{text[:40]}",
            latency_ms=latency_ms,
            model=runtime_cfg.model,
        )
    except Exception as exc:
        latency_ms = int((time.monotonic() - started) * 1000)
        safe_msg = _redact_secret(str(exc), runtime_cfg.api_key)
        return AITestResult(
            ok=False,
            message=f"连接失败：{safe_msg}",
            latency_ms=latency_ms,
            model=runtime_cfg.model,
        )
    finally:
        close_fn = getattr(client, "close", None)
        if callable(close_fn):
            await close_fn()
