"""FastAPI Pydantic 请求与响应模型。"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

RecordType = Literal["report", "diagnosis", "examination", "prescription", "symptom"]
IndicatorStatus = Literal["normal", "high", "low", "abnormal"]
Gender = Literal["male", "female"]


class AttachmentOut(BaseModel):
    id: str
    filename: str
    url: str
    original_name: str
    mime_type: str
    size: int
    kind: Literal["image", "pdf"]


class MemberBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    relation: str | None = None
    gender: Gender | None = None
    birthday: str | None = None
    blood_type: str | None = None
    allergies: str | None = None
    chronic_diseases: str | None = None
    avatar: str | None = None


class MemberCreate(MemberBase):
    pass


class MemberUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    relation: str | None = None
    gender: Gender | None = None
    birthday: str | None = None
    blood_type: str | None = None
    allergies: str | None = None
    chronic_diseases: str | None = None
    avatar: str | None = None


class MemberOut(MemberBase):
    id: str
    created_at: str
    updated_at: str
    record_count: int = 0
    abnormal_count: int = 0


class IndicatorInput(BaseModel):
    category: str | None = None
    name: str = Field(..., min_length=1, max_length=200)
    canonical_name: str | None = None
    code: str | None = None
    value_num: float | None = Field(default=None, allow_inf_nan=False)
    value_text: str = Field(..., max_length=200)
    unit: str | None = None
    ref_low: float | None = Field(default=None, allow_inf_nan=False)
    ref_high: float | None = Field(default=None, allow_inf_nan=False)
    ref_range: str | None = None
    status: IndicatorStatus | None = None
    measured_at: str | None = None
    notes: str | None = None


class IndicatorCreate(IndicatorInput):
    record_id: str
    member_id: str | None = None


class IndicatorUpdate(BaseModel):
    category: str | None = None
    name: str | None = Field(default=None, min_length=1, max_length=200)
    code: str | None = None
    value_num: float | None = Field(default=None, allow_inf_nan=False)
    value_text: str | None = Field(default=None, max_length=200)
    unit: str | None = None
    ref_low: float | None = Field(default=None, allow_inf_nan=False)
    ref_high: float | None = Field(default=None, allow_inf_nan=False)
    ref_range: str | None = None
    status: IndicatorStatus | None = None
    measured_at: str | None = None
    notes: str | None = None


class IndicatorOut(BaseModel):
    id: str
    record_id: str
    member_id: str
    member_name: str | None = None
    record_title: str | None = None
    hospital: str | None = None
    category: str
    name: str
    canonical_name: str
    code: str | None = None
    value_num: float | None = None
    value_text: str
    unit: str | None = None
    ref_low: float | None = None
    ref_high: float | None = None
    ref_range: str | None = None
    status: IndicatorStatus
    measured_at: str | None = None
    notes: str | None = None
    created_at: str


class IndicatorGroupOut(BaseModel):
    category: str
    items: list[IndicatorOut]


class MemberIndicatorsSummaryOut(BaseModel):
    member_id: str
    total_count: int
    abnormal_count: int
    categories: list[str]
    abnormal: list[IndicatorOut]
    groups: list[IndicatorGroupOut]


class IndicatorTrendPointOut(BaseModel):
    id: str
    record_id: str
    record_title: str | None = None
    hospital: str | None = None
    measured_at: str
    value_num: float | None = None
    value_text: str
    unit: str | None = None
    ref_low: float | None = None
    ref_high: float | None = None
    ref_range: str | None = None
    status: IndicatorStatus
    notes: str | None = None


class IndicatorTrendOut(BaseModel):
    member_id: str
    canonical_name: str
    code: str | None = None
    category: str
    unit: str | None = None
    points: list[IndicatorTrendPointOut]


class RecordOut(BaseModel):
    id: str
    member_id: str
    member_name: str
    type: RecordType
    title: str | None = None
    hospital: str | None = None
    department: str | None = None
    doctor: str | None = None
    visit_date: str | None = None
    content: str | None = None
    ai_summary: str | None = None
    ocr_raw: str | None = None
    attachments: list[AttachmentOut]
    tags: list[str]
    indicator_count: int = 0
    abnormal_count: int = 0
    created_at: str
    updated_at: str


class RecordDetailOut(RecordOut):
    indicators: list[IndicatorOut]


class SymptomCreate(BaseModel):
    member_id: str
    symptom: str = Field(..., min_length=1, max_length=200)
    severity: int | None = Field(default=None, ge=1, le=10)
    body_parts: list[str] = Field(default_factory=list)
    description: str | None = None
    triggers: str | None = None
    relief_methods: str | None = None
    logged_at: str | None = None


class SymptomUpdate(BaseModel):
    symptom: str | None = Field(default=None, min_length=1, max_length=200)
    severity: int | None = Field(default=None, ge=1, le=10)
    body_parts: list[str] | None = None
    description: str | None = None
    triggers: str | None = None
    relief_methods: str | None = None
    logged_at: str | None = None


class SymptomOut(BaseModel):
    id: str
    member_id: str
    member_name: str
    symptom: str
    severity: int | None = None
    body_parts: list[str]
    description: str | None = None
    triggers: str | None = None
    relief_methods: str | None = None
    logged_at: str
    created_at: str


class MedicationCreate(BaseModel):
    member_id: str
    record_id: str | None = None
    name: str = Field(..., min_length=1, max_length=200)
    dosage: str | None = None
    frequency: str | None = None
    start_date: str | None = None
    end_date: str | None = None
    notes: str | None = None
    is_active: bool = True


class MedicationUpdate(BaseModel):
    record_id: str | None = None
    name: str | None = Field(default=None, min_length=1, max_length=200)
    dosage: str | None = None
    frequency: str | None = None
    start_date: str | None = None
    end_date: str | None = None
    notes: str | None = None
    is_active: bool | None = None


class MedicationOut(BaseModel):
    id: str
    member_id: str
    member_name: str
    record_id: str | None = None
    name: str
    dosage: str | None = None
    frequency: str | None = None
    start_date: str | None = None
    end_date: str | None = None
    notes: str | None = None
    is_active: bool
    created_at: str


class AISettingsOut(BaseModel):
    base_url: str
    model: str
    vision_model: str
    timeout_seconds: float
    max_pdf_pages: int
    has_api_key: bool
    api_key_masked: str
    configured: bool


class AISettingsUpdate(BaseModel):
    base_url: str = ""
    api_key: str | None = None
    model: str = ""
    vision_model: str = ""
    timeout_seconds: float = Field(default=90.0, ge=5.0, le=600.0, allow_inf_nan=False)
    max_pdf_pages: int = Field(default=12, ge=1, le=100)
    clear_api_key: bool = False


class AITestRequest(BaseModel):
    base_url: str | None = None
    api_key: str | None = None
    model: str | None = None
    vision_model: str | None = None
    timeout_seconds: float | None = Field(default=None, ge=5.0, le=600.0, allow_inf_nan=False)


class AITestOut(BaseModel):
    ok: bool
    message: str
    latency_ms: int
    model: str


class ParsedIndicatorOut(BaseModel):
    category: str
    name: str
    canonical_name: str
    code: str | None = None
    value_num: float | None = None
    value_text: str
    unit: str | None = None
    ref_low: float | None = None
    ref_high: float | None = None
    ref_range: str | None = None
    status: IndicatorStatus
    notes: str | None = None


class AIParseOut(BaseModel):
    type: RecordType
    title: str | None = None
    hospital: str | None = None
    department: str | None = None
    doctor: str | None = None
    visit_date: str | None = None
    ai_summary: str | None = None
    content: str | None = None
    ocr_raw: str
    indicators: list[ParsedIndicatorOut]
    warnings: list[str]


class HealthOut(BaseModel):
    status: Literal["ok"]
    db_ok: bool
    ai_configured: bool
    data_dir: str


class DeleteOut(BaseModel):
    deleted: bool
