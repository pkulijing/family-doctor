"""兼容 OpenAI 协议的体检报告 / 就诊单据 AI 解析服务。"""

from __future__ import annotations

import asyncio
import base64
import datetime as dt
import json
import mimetypes
import re
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from openai import AsyncOpenAI
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from family_doctor.services.indicator_normalizer import (
    NormalizedIndicator,
    build_indicator_dedupe_key,
    expand_and_normalize_indicator,
    is_acute_visit_sign,
    is_invoice_like_indicator,
)
from family_doctor.services.pdf_service import PdfProcessingError, extract_pdf_content

_DEFAULT_CHUNK_SIZE = 16000
_IMAGES_PER_BATCH = 4
_MAX_TEXT_CHUNKS = 12
_MAX_VISION_IMAGES = 24
_CODE_FENCE_RE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL | re.IGNORECASE)
_VALID_RECORD_TYPES = frozenset({"report", "diagnosis", "examination", "prescription", "symptom"})
_PATIENT_NAME_PREFIX_RE = re.compile(r"^(?:受检者|受检人|体检人|姓名|患者|病人)\s*[:：]\s*")
_CJK_SPACE_RE = re.compile(r"(?<=[\u4e00-\u9fff])\s+(?=[\u4e00-\u9fff])")
_PLACEHOLDER_NAMES = frozenset(
    {
        "未知",
        "无",
        "空",
        "未填写",
        "未提供",
        "不详",
        "null",
        "none",
        "n/a",
        "-",
        "--",
        "本人",
    }
)
_VISIT_DATE_RE = re.compile(r"(\d{4})\s*[-/.年]\s*(\d{1,2})\s*[-/.月]\s*(\d{1,2})(?:\s*日)?")
_HOSPITAL_NOISE_RE = re.compile(r"[\s()（）\-—·.。、,，]")
_GENERIC_HOSPITAL_NAMES = frozenset(
    {
        "人民医院",
        "中心医院",
        "第一医院",
        "第二医院",
        "中医院",
        "附属医院",
        "综合医院",
        "妇幼保健院",
        "儿童医院",
        "社区医院",
        "卫生服务中心",
    }
)
_AUXILIARY_DEPARTMENTS = frozenset(
    {
        "检验科",
        "检验中心",
        "医学检验科",
        "临床检验科",
        "放射科",
        "影像科",
        "医学影像科",
        "超声科",
        "超声医学科",
        "b超室",
        "彩超室",
        "病理科",
        "功能科",
        "心电图室",
        "核医学科",
        "内镜中心",
        "药房",
        "收费处",
    }
)
_AUXILIARY_KEYWORDS = ("检验", "放射", "影像", "超声", "病理", "心电图")
_DEPARTMENT_SUFFIX_RE = re.compile(r"(?:特需门诊|专家门诊|普通门诊|门诊部|门诊|住院部|病房|诊室)$")

_SYSTEM_PROMPT = (
    "你是专业的中文医疗单据与体检报告结构化提取助手。"
    "请严格依据输入内容提取信息，不要编造未出现的数值或结论。"
    "输入可能是综合体检报告、门诊/住院病历、诊断证明、化验/影像检查单、处方笺或医疗收费票据（发票）：\n"
    "- 综合体检报告：type 填 report\n"
    "- 门诊/住院病历、诊断证明：type 填 diagnosis\n"
    "- 检验/化验/影像检查报告：type 填 examination\n"
    "- 处方笺/药单：type 填 prescription，并在 content 中完整列出药名、规格与用法用量\n"
    "- 医疗收费票据/发票：type 填 diagnosis，is_invoice 填 true，务必提取 patient_name、hospital、visit_date、department，"
    'title 标注"医疗收费票据"，content 完整记明收费项目、金额与医保结算明细，以便合并到当次就诊；'
    "indicators 必须输出空数组 []，严禁把费用金额或医保结算条目放进 indicators。\n"
    "- 病历中的既往史、个人史、家族史请写入 content，不要写入 indicators。\n"
    "- 门诊/急诊病历（type=diagnosis）中的主诉、病史及医生问诊查体产生的局部急性体征"
    "（如压痛、叩痛、挤压征、反跳痛、充血、红肿、活动受限等）请完整写入 content 和 ai_summary，"
    "不要拆入 indicators；仅提取客观化验数值、仪器测量值（视力、眼压、角膜曲率、血压、心率、血糖、血常规等）"
    "及明确专科/影像检查结论。\n"
    "仅输出一个合法 JSON 对象，字段如下：\n"
    "{\n"
    '  "type": "report | diagnosis | examination | prescription | symptom",\n'
    '  "is_invoice": false,\n'
    '  "patient_name": "受检者或患者真实姓名（如报告中出现，注意区分受检者姓名与医生/主检医师姓名；未出现则填 null）",\n'
    '  "patient_gender": "male | female（仅在报告明确标注受检者性别时填写，否则填 null）",\n'
    '  "title": "简要标题，如 2026年度体检报告 / 呼吸内科门诊病历 / 医疗收费票据",\n'
    '  "hospital": "医院或体检机构名称",\n'
    '  "department": "科室",\n'
    '  "doctor": "医生姓名",\n'
    '  "visit_date": "YYYY-MM-DD",\n'
    '  "ai_summary": "重点结论、异常项与建议摘要（2-4句）",\n'
    '  "content": "关键诊疗信息、检查结论、处方用药或收费明细",\n'
    '  "indicators": [\n'
    "    {\n"
    '      "name": "报告原始指标名称（血压可保留 120/80 或拆为收缩压/舒张压；视力请注明左/右与裸眼/矫正）",\n'
    '      "code": "英文缩写（可选）",\n'
    '      "category": "报告原文所属检查大类/表头，如 血常规 / 尿常规 / 尿镜检 / 眼科 / 血流变 / 甲状腺超声（重要，用于区分尿检与血检）",\n'
    '      "value_text": "原始结果文本，如 5.4 或 阴性 或 120/80",\n'
    '      "unit": "原始单位（可选）",\n'
    '      "ref_range": "参考范围原文，如 3.9-6.1 或 <5.2（可选）",\n'
    '      "status": "normal | high | low | abnormal | not_done（未检/免做填 not_done）",\n'
    '      "notes": "异常说明（可选）"\n'
    "    }\n"
    "  ]\n"
    "}"
)


def normalize_visit_date(raw: str | None) -> str | None:
    """将常见中文/斜杠/点号日期规范化为合法 YYYY-MM-DD。"""
    if not raw or not isinstance(raw, str):
        return None
    match = _VISIT_DATE_RE.search(raw.strip())
    if not match:
        return None
    year, month, day = int(match.group(1)), int(match.group(2)), int(match.group(3))
    try:
        parsed = dt.date(year, month, day)
    except ValueError:
        return None
    return parsed.isoformat()


def normalize_hospital_name(raw: str | None) -> str:
    """归一化医院名称用于同次就诊比对，占位词返回空串。"""
    if not raw or not isinstance(raw, str):
        return ""
    stripped = raw.strip()
    if not stripped or stripped.casefold() in _PLACEHOLDER_NAMES:
        return ""
    cleaned = _HOSPITAL_NOISE_RE.sub("", stripped).casefold()
    if not cleaned or cleaned in _PLACEHOLDER_NAMES:
        return ""
    return cleaned


def hospitals_match(a: str | None, b: str | None) -> bool:
    """判断两条记录是否属于同一家医院（归一化相等，或非泛化名称安全包含）。"""
    na = normalize_hospital_name(a)
    nb = normalize_hospital_name(b)
    if not na or not nb:
        return False
    if na == nb:
        return True
    shorter, longer = (na, nb) if len(na) <= len(nb) else (nb, na)
    if len(shorter) < 4 or shorter in _GENERIC_HOSPITAL_NAMES:
        return False
    return shorter in longer


def normalize_department_name(raw: str | None) -> str:
    """归一化科室名称：去空白/标点与门诊等常见后缀，占位词返回空串。"""
    if not raw or not isinstance(raw, str):
        return ""
    stripped = raw.strip()
    if not stripped or stripped.casefold() in _PLACEHOLDER_NAMES:
        return ""
    cleaned = _HOSPITAL_NOISE_RE.sub("", stripped).casefold()
    if not cleaned or cleaned in _PLACEHOLDER_NAMES:
        return ""
    trimmed = _DEPARTMENT_SUFFIX_RE.sub("", cleaned).strip()
    return trimmed or cleaned


def is_auxiliary_department(raw: str | None) -> bool:
    """判断科室是否属于检验/影像/病理/药房等辅助检查科室。"""
    norm = normalize_department_name(raw)
    if not norm:
        return False
    return norm in _AUXILIARY_DEPARTMENTS or any(kw in norm for kw in _AUXILIARY_KEYWORDS)


def departments_match(a: str | None, b: str | None) -> bool:
    """判断两个临床科室是否为同一科室。"""
    na = normalize_department_name(a)
    nb = normalize_department_name(b)
    if not na or not nb:
        return False
    if na == nb:
        return True
    if is_auxiliary_department(na) or is_auxiliary_department(nb):
        return False
    shorter, longer = (na, nb) if len(na) <= len(nb) else (nb, na)
    return len(shorter) >= 3 and shorter in longer


def normalize_patient_name(raw: str | None) -> str | None:
    """规范化 AI 提取的受检者姓名，折叠中文间空格并过滤占位词。"""
    if not raw or not isinstance(raw, str):
        return None
    cleaned = _PATIENT_NAME_PREFIX_RE.sub("", raw.strip()).strip()
    if not cleaned:
        return None
    cleaned = _CJK_SPACE_RE.sub("", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if not cleaned or cleaned.casefold() in _PLACEHOLDER_NAMES or len(cleaned) > 50:
        return None
    return cleaned


def normalize_patient_gender(raw: str | None) -> Literal["male", "female"] | None:
    """规范化受检者性别为 male / female。"""
    if not raw or not isinstance(raw, str):
        return None
    token = raw.strip().casefold()
    if token in {"男", "male", "m"}:
        return "male"
    if token in {"女", "female", "f"}:
        return "female"
    return None


def _member_match_key(name: str) -> str:
    return re.sub(r"\s+", "", name).casefold()


def match_member_by_name(
    members: Sequence[Mapping[str, Any]],
    patient_name: str | None,
) -> Mapping[str, Any] | None:
    """按归一化姓名精确匹配家庭成员。"""
    normalized = normalize_patient_name(patient_name)
    if not normalized:
        return None
    target_key = _member_match_key(normalized)
    for member in members:
        candidate = member["name"]
        if isinstance(candidate, str) and _member_match_key(candidate) == target_key:
            return member
    return None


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
    is_invoice: bool | None = None
    patient_name: str | None = None
    patient_gender: str | None = None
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
                    self.patient_name,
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
    canonical_code: str | None
    code: str | None
    value_type: str
    value_num: float | None
    value_text: str
    unit: str | None
    ref_low: float | None
    ref_high: float | None
    ref_range: str | None
    status: str
    notes: str | None = None
    raw_category: str | None = None
    raw_name: str | None = None
    raw_value_text: str | None = None
    raw_unit: str | None = None
    raw_ref_range: str | None = None
    source_group_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "category": self.category,
            "name": self.name,
            "canonical_name": self.canonical_name,
            "canonical_code": self.canonical_code,
            "code": self.code,
            "value_type": self.value_type,
            "value_num": self.value_num,
            "value_text": self.value_text,
            "unit": self.unit,
            "ref_low": self.ref_low,
            "ref_high": self.ref_high,
            "ref_range": self.ref_range,
            "status": self.status,
            "notes": self.notes,
            "raw_category": self.raw_category,
            "raw_name": self.raw_name,
            "raw_value_text": self.raw_value_text,
            "raw_unit": self.raw_unit,
            "raw_ref_range": self.raw_ref_range,
            "source_group_id": self.source_group_id,
        }


@dataclass
class AIParseResult:
    """AI 解析后的聚合结果。"""

    type: str = "report"
    patient_name: str | None = None
    patient_gender: Literal["male", "female"] | None = None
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
            "patient_name": self.patient_name,
            "patient_gender": self.patient_gender,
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


_INVOICE_KEYWORDS_RE = re.compile(r"(?:收费票据|医疗收费|发票|收据|收费凭证|门诊收费)")


def _payload_is_invoice(payload: _RawParsePayload) -> bool:
    if payload.is_invoice is True:
        return True
    haystack = f"{payload.title or ''} {payload.content or ''}"
    if not _INVOICE_KEYWORDS_RE.search(haystack):
        return False
    if not payload.indicators:
        return True
    return all(
        is_invoice_like_indicator(
            category=ind.category,
            name=ind.name,
            unit=ind.unit,
        )
        for ind in payload.indicators
    )


def _to_parsed_indicator(item: NormalizedIndicator) -> ParsedIndicator:
    return ParsedIndicator(
        category=item.category,
        name=item.name,
        canonical_name=item.canonical_name,
        canonical_code=item.canonical_code,
        code=item.code,
        value_type=item.value_type,
        value_num=item.value_num,
        value_text=item.value_text,
        unit=item.unit,
        ref_low=item.ref_low,
        ref_high=item.ref_high,
        ref_range=item.ref_range,
        status=item.status,
        notes=item.notes,
        raw_category=item.raw_category,
        raw_name=item.raw_name,
        raw_value_text=item.raw_value_text,
        raw_unit=item.raw_unit,
        raw_ref_range=item.raw_ref_range,
        source_group_id=item.source_group_id,
    )


def _indicator_dedupe_key(ind: ParsedIndicator) -> tuple[str, str, str]:
    """同记录去重键：若数值部分相同（如 '47.50' 与 '47.50 (7.11 mm)'），视为同一条并保留更完整项。"""
    return build_indicator_dedupe_key(ind.canonical_name, ind.value_num, ind.value_text, ind.unit)


def _is_richer_indicator(candidate: ParsedIndicator, existing: ParsedIndicator) -> bool:
    cand_score = (
        1 if candidate.ref_range else 0,
        len(candidate.value_text or ""),
        1 if candidate.notes else 0,
    )
    exist_score = (
        1 if existing.ref_range else 0,
        len(existing.value_text or ""),
        1 if existing.notes else 0,
    )
    return cand_score > exist_score


def _merge_payload(
    target: AIParseResult,
    payload: _RawParsePayload,
    seen_keys: dict[tuple[str, str, str], int],
    *,
    type_locked: bool,
) -> bool:
    if payload.type and payload.type.strip() in _VALID_RECORD_TYPES and not type_locked:
        target.type = payload.type.strip()
        type_locked = True
    if not target.patient_name:
        normalized_name = normalize_patient_name(payload.patient_name)
        if normalized_name:
            target.patient_name = normalized_name
    if not target.patient_gender:
        normalized_gender = normalize_patient_gender(payload.patient_gender)
        if normalized_gender:
            target.patient_gender = normalized_gender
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
        if not incoming or not isinstance(incoming, str):
            continue
        cleaned = normalize_visit_date(incoming) if field_name == "visit_date" else incoming.strip()
        if cleaned and not getattr(target, field_name):
            setattr(target, field_name, cleaned)

    is_inv = _payload_is_invoice(payload)
    if is_inv:
        # 发票/收费票据的费用明细已完整写入 content，不生成临床指标
        return type_locked

    chunk_type = (
        payload.type.strip()
        if (payload.type and payload.type.strip() in _VALID_RECORD_TYPES)
        else target.type
    )

    for raw_ind in payload.indicators:
        if is_invoice_like_indicator(
            category=raw_ind.category,
            name=raw_ind.name,
            unit=raw_ind.unit,
        ):
            continue
        expanded = expand_and_normalize_indicator(
            name=raw_ind.name,
            code=raw_ind.code,
            category=raw_ind.category,
            value_text=str(raw_ind.value_text),
            unit=raw_ind.unit,
            ref_range=raw_ind.ref_range,
            status=raw_ind.status,
            notes=raw_ind.notes,
            gender=target.patient_gender,
        )
        for item in expanded:
            if chunk_type == "diagnosis" and is_acute_visit_sign(
                name=item.name,
                value_text=item.value_text,
                canonical_code=item.canonical_code,
                value_num=item.value_num,
            ):
                continue
            normalized = _to_parsed_indicator(item)
            dedupe_key = _indicator_dedupe_key(normalized)
            if dedupe_key in seen_keys:
                existing_idx = seen_keys[dedupe_key]
                existing = target.indicators[existing_idx]
                if _is_richer_indicator(normalized, existing):
                    target.indicators[existing_idx] = normalized
                continue
            seen_keys[dedupe_key] = len(target.indicators)
            target.indicators.append(normalized)
    return type_locked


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
    default_type: str = "report",
) -> AIParseResult:
    """解析一份或多份医疗附件（图片或 PDF）并聚合为结构化记录。"""
    if not files:
        raise AIParseError("没有可解析的附件")
    _validate_config(runtime_cfg)

    resolved_default_type = default_type if default_type in _VALID_RECORD_TYPES else "report"
    result = AIParseResult(type=resolved_default_type)
    type_locked = False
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
                type_locked = _merge_payload(result, payload, seen_keys, type_locked=type_locked)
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
                type_locked = _merge_payload(result, payload, seen_keys, type_locked=type_locked)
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
