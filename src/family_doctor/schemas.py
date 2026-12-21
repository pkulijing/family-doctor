"""FastAPI Pydantic 请求与响应模型。"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

RecordType = Literal["report", "diagnosis", "examination", "prescription", "symptom"]
IndicatorStatus = Literal["normal", "high", "low", "abnormal", "not_done"]
IndicatorValueType = Literal["numeric", "semi_quant", "text"]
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
    canonical_code: str | None = None
    code: str | None = None
    value_type: IndicatorValueType | None = None
    value_num: float | None = Field(default=None, allow_inf_nan=False)
    value_text: str = Field(..., max_length=2000)
    unit: str | None = None
    ref_low: float | None = Field(default=None, allow_inf_nan=False)
    ref_high: float | None = Field(default=None, allow_inf_nan=False)
    ref_range: str | None = None
    status: IndicatorStatus | None = None
    measured_at: str | None = None
    notes: str | None = None
    raw_category: str | None = None
    raw_name: str | None = None
    raw_value_text: str | None = None
    raw_unit: str | None = None
    raw_ref_range: str | None = None
    source_group_id: str | None = None


class IndicatorCreate(IndicatorInput):
    record_id: str
    member_id: str | None = None


class IndicatorUpdate(BaseModel):
    category: str | None = None
    name: str | None = Field(default=None, min_length=1, max_length=200)
    code: str | None = None
    value_num: float | None = Field(default=None, allow_inf_nan=False)
    value_text: str | None = Field(default=None, max_length=2000)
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
    canonical_code: str | None = None
    code: str | None = None
    value_type: IndicatorValueType = "numeric"
    value_num: float | None = None
    value_text: str
    unit: str | None = None
    ref_low: float | None = None
    ref_high: float | None = None
    ref_range: str | None = None
    status: IndicatorStatus
    measured_at: str | None = None
    notes: str | None = None
    raw_category: str | None = None
    raw_name: str | None = None
    raw_value_text: str | None = None
    raw_unit: str | None = None
    raw_ref_range: str | None = None
    source_group_id: str | None = None
    record_type: RecordType | None = None
    record_count: int | None = None
    report_count: int | None = None
    visit_count: int | None = None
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
    checkup_count: int = 0
    followup_count: int = 0
    visit_once_count: int = 0
    checkup_groups: list[IndicatorGroupOut] = Field(default_factory=list)
    followup_groups: list[IndicatorGroupOut] = Field(default_factory=list)
    visit_once_groups: list[IndicatorGroupOut] = Field(default_factory=list)


class IndicatorTrendPointOut(BaseModel):
    id: str
    record_id: str
    record_title: str | None = None
    record_type: RecordType | None = None
    hospital: str | None = None
    measured_at: str
    name: str | None = None
    value_num: float | None = None
    value_text: str
    unit: str | None = None
    ref_low: float | None = None
    ref_high: float | None = None
    ref_range: str | None = None
    status: IndicatorStatus
    notes: str | None = None
    raw_name: str | None = None
    raw_value_text: str | None = None
    raw_unit: str | None = None
    raw_ref_range: str | None = None


class IndicatorPairedSeriesOut(BaseModel):
    canonical_name: str
    canonical_code: str | None = None
    short_label: str
    unit: str | None = None
    points: list[IndicatorTrendPointOut]


class IndicatorTrendOut(BaseModel):
    member_id: str
    canonical_name: str
    canonical_code: str | None = None
    code: str | None = None
    category: str
    value_type: IndicatorValueType = "numeric"
    unit: str | None = None
    points: list[IndicatorTrendPointOut]
    pair_group_title: str | None = None
    paired_series: list[IndicatorPairedSeriesOut] = Field(default_factory=list)


class RenormalizeRequest(BaseModel):
    remove_invoice_items: bool = True


class RenormalizeSampleOut(BaseModel):
    record_title: str | None = None
    measured_at: str | None = None
    change_type: str
    before: str
    after: str


class RenormalizePreviewOut(BaseModel):
    total_before: int
    total_after: int
    unique_canonical_before: int
    unique_canonical_after: int
    unique_category_before: int
    unique_category_after: int
    split_source_count: int
    split_output_count: int
    unit_converted_count: int
    status_fixed_count: int
    false_abnormal_fixed_count: int
    category_fixed_count: int
    canonical_changed_count: int
    deduped_count: int
    invoice_items_count: int
    invoice_items_removed: int
    samples: list[RenormalizeSampleOut] = Field(default_factory=list)


class RenormalizeApplyOut(RenormalizePreviewOut):
    inserted_count: int
    updated_count: int
    deleted_count: int
    unchanged_count: int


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


class RecordMergeRequest(BaseModel):
    target_record_id: str = Field(..., min_length=1)
    source_record_ids: list[str] = Field(..., min_length=1)
    title: str | None = Field(default=None, max_length=200)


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
    canonical_code: str | None = None
    code: str | None = None
    value_type: IndicatorValueType = "numeric"
    value_num: float | None = None
    value_text: str
    unit: str | None = None
    ref_low: float | None = None
    ref_high: float | None = None
    ref_range: str | None = None
    status: IndicatorStatus
    notes: str | None = None
    raw_category: str | None = None
    raw_name: str | None = None
    raw_value_text: str | None = None
    raw_unit: str | None = None
    raw_ref_range: str | None = None
    source_group_id: str | None = None


class AIParseOut(BaseModel):
    type: RecordType
    patient_name: str | None = None
    patient_gender: Gender | None = None
    matched_member_id: str | None = None
    matched_member_name: str | None = None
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


AIImportMemberAction = Literal[
    "matched", "created", "specified", "fallback_single", "needs_selection"
]


class AIImportOut(BaseModel):
    status: Literal["created", "needs_member"]
    record: RecordDetailOut | None = None
    parsed: AIParseOut
    member_action: AIImportMemberAction
    merged_into_existing: bool = False
    warnings: list[str] = Field(default_factory=list)


ImportBatchStatus = Literal["queued", "processing", "completed"]
ImportTaskStatus = Literal["pending", "processing", "completed", "needs_member", "failed"]


class ImportBatchCreate(BaseModel):
    merge_same_visit: bool = True
    member_id: str | None = None


class ImportTaskOut(BaseModel):
    id: str
    batch_id: str
    original_name: str
    attachment: AttachmentOut
    status: ImportTaskStatus
    record_id: str | None = None
    record_title: str | None = None
    member_id: str | None = None
    member_name: str | None = None
    visit_date: str | None = None
    hospital: str | None = None
    record_type: RecordType | None = None
    indicator_count: int = 0
    merged_into_existing: bool = False
    member_action: str | None = None
    patient_name: str | None = None
    patient_gender: Gender | None = None
    ai_summary: str | None = None
    warnings: list[str] = Field(default_factory=list)
    error_message: str | None = None
    created_at: str
    updated_at: str


class ImportBatchSummaryOut(BaseModel):
    id: str
    status: ImportBatchStatus
    merge_same_visit: bool
    explicit_member_id: str | None = None
    explicit_member_name: str | None = None
    total_count: int
    pending_count: int
    processing_count: int
    completed_count: int
    needs_member_count: int
    failed_count: int
    merged_count: int
    created_at: str
    updated_at: str


class ImportBatchDetailOut(ImportBatchSummaryOut):
    tasks: list[ImportTaskOut]


class ImportBatchFilesOut(BaseModel):
    batch: ImportBatchSummaryOut
    added_tasks: list[ImportTaskOut]
    rejected: list[str]


class ImportTaskAssignMemberRequest(BaseModel):
    member_id: str | None = None
    new_member_name: str | None = Field(default=None, max_length=100)
    new_member_gender: Gender | None = None
    apply_to_same_name: bool = False


class ImportTaskAssignOut(BaseModel):
    assigned_count: int
    batch: ImportBatchDetailOut


class HealthOut(BaseModel):
    status: Literal["ok"]
    db_ok: bool
    ai_configured: bool
    data_dir: str


class DeleteOut(BaseModel):
    deleted: bool
