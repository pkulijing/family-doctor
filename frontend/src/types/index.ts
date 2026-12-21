export type RecordType = "report" | "diagnosis" | "examination" | "prescription" | "symptom";
export type IndicatorStatus = "normal" | "high" | "low" | "abnormal";
export type Gender = "male" | "female";

export interface Attachment {
  id: string;
  filename: string;
  url: string;
  original_name: string;
  mime_type: string;
  size: number;
  kind: "image" | "pdf";
}

export interface Member {
  id: string;
  name: string;
  relation: string | null;
  gender: Gender | null;
  birthday: string | null;
  blood_type: string | null;
  allergies: string | null;
  chronic_diseases: string | null;
  avatar: string | null;
  created_at: string;
  updated_at: string;
  record_count: number;
  abnormal_count: number;
}

export interface MemberPayload {
  name: string;
  relation?: string | null;
  gender?: Gender | null;
  birthday?: string | null;
  blood_type?: string | null;
  allergies?: string | null;
  chronic_diseases?: string | null;
  avatar?: string | null;
}

export interface IndicatorInput {
  category?: string | null;
  name: string;
  canonical_name?: string | null;
  code?: string | null;
  value_num?: number | null;
  value_text: string;
  unit?: string | null;
  ref_low?: number | null;
  ref_high?: number | null;
  ref_range?: string | null;
  status?: IndicatorStatus | null;
  measured_at?: string | null;
  notes?: string | null;
}

export interface Indicator {
  id: string;
  record_id: string;
  member_id: string;
  member_name: string | null;
  record_title: string | null;
  hospital: string | null;
  category: string;
  name: string;
  canonical_name: string;
  code: string | null;
  value_num: number | null;
  value_text: string;
  unit: string | null;
  ref_low: number | null;
  ref_high: number | null;
  ref_range: string | null;
  status: IndicatorStatus;
  measured_at: string | null;
  notes: string | null;
  created_at: string;
}

export interface IndicatorGroup {
  category: string;
  items: Indicator[];
}

export interface MemberIndicatorsSummary {
  member_id: string;
  total_count: number;
  abnormal_count: number;
  categories: string[];
  abnormal: Indicator[];
  groups: IndicatorGroup[];
}

export interface IndicatorTrendPoint {
  id: string;
  record_id: string;
  record_title: string | null;
  hospital: string | null;
  measured_at: string;
  value_num: number | null;
  value_text: string;
  unit: string | null;
  ref_low: number | null;
  ref_high: number | null;
  ref_range: string | null;
  status: IndicatorStatus;
  notes: string | null;
}

export interface IndicatorTrend {
  member_id: string;
  canonical_name: string;
  code: string | null;
  category: string;
  unit: string | null;
  points: IndicatorTrendPoint[];
}

export interface MedicalRecord {
  id: string;
  member_id: string;
  member_name: string;
  type: RecordType;
  title: string | null;
  hospital: string | null;
  department: string | null;
  doctor: string | null;
  visit_date: string | null;
  content: string | null;
  ai_summary: string | null;
  ocr_raw: string | null;
  attachments: Attachment[];
  tags: string[];
  indicator_count: number;
  abnormal_count: number;
  created_at: string;
  updated_at: string;
}

export interface MedicalRecordDetail extends MedicalRecord {
  indicators: Indicator[];
}

export interface SymptomLog {
  id: string;
  member_id: string;
  member_name: string;
  symptom: string;
  severity: number | null;
  body_parts: string[];
  description: string | null;
  triggers: string | null;
  relief_methods: string | null;
  logged_at: string;
  created_at: string;
}

export interface Medication {
  id: string;
  member_id: string;
  member_name: string;
  record_id: string | null;
  name: string;
  dosage: string | null;
  frequency: string | null;
  start_date: string | null;
  end_date: string | null;
  notes: string | null;
  is_active: boolean;
  created_at: string;
}

export interface AISettings {
  base_url: string;
  model: string;
  vision_model: string;
  timeout_seconds: number;
  max_pdf_pages: number;
  has_api_key: boolean;
  api_key_masked: string;
  configured: boolean;
}

export interface AISettingsUpdate {
  base_url: string;
  api_key?: string | null;
  model: string;
  vision_model: string;
  timeout_seconds: number;
  max_pdf_pages: number;
  clear_api_key: boolean;
}

export interface AITestResult {
  ok: boolean;
  message: string;
  latency_ms: number;
  model: string;
}

export interface AIParseResult {
  type: RecordType;
  patient_name?: string | null;
  patient_gender?: Gender | null;
  matched_member_id?: string | null;
  matched_member_name?: string | null;
  title: string | null;
  hospital: string | null;
  department: string | null;
  doctor: string | null;
  visit_date: string | null;
  ai_summary: string | null;
  content: string | null;
  ocr_raw: string;
  indicators: IndicatorInput[];
  warnings: string[];
}

export type AIImportMemberAction =
  "matched" | "created" | "specified" | "fallback_single" | "needs_selection";

export interface AIImportResult {
  status: "created" | "needs_member";
  record: MedicalRecordDetail | null;
  parsed: AIParseResult;
  member_action: AIImportMemberAction;
  merged_into_existing?: boolean;
  warnings: string[];
}

export type ImportBatchStatus = "queued" | "processing" | "completed";
export type ImportTaskStatus = "pending" | "processing" | "completed" | "needs_member" | "failed";

export interface ImportTask {
  id: string;
  batch_id: string;
  original_name: string;
  attachment: Attachment;
  status: ImportTaskStatus;
  record_id: string | null;
  record_title: string | null;
  member_id: string | null;
  member_name: string | null;
  visit_date: string | null;
  hospital: string | null;
  record_type: RecordType | null;
  indicator_count: number;
  merged_into_existing: boolean;
  member_action: string | null;
  patient_name: string | null;
  patient_gender: Gender | null;
  ai_summary: string | null;
  warnings: string[];
  error_message: string | null;
  created_at: string;
  updated_at: string;
}

export interface ImportBatchSummary {
  id: string;
  status: ImportBatchStatus;
  merge_same_visit: boolean;
  explicit_member_id: string | null;
  explicit_member_name: string | null;
  total_count: number;
  pending_count: number;
  processing_count: number;
  completed_count: number;
  needs_member_count: number;
  failed_count: number;
  merged_count: number;
  created_at: string;
  updated_at: string;
}

export interface ImportBatchDetail extends ImportBatchSummary {
  tasks: ImportTask[];
}

export interface ImportBatchFilesResult {
  batch: ImportBatchSummary;
  added_tasks: ImportTask[];
  rejected: string[];
}

export interface ImportTaskAssignResult {
  assigned_count: number;
  batch: ImportBatchDetail;
}

export interface HealthInfo {
  status: "ok";
  db_ok: boolean;
  ai_configured: boolean;
  data_dir: string;
}

export const RECORD_TYPE_LABELS: Record<RecordType, string> = {
  report: "体检报告",
  diagnosis: "诊断",
  examination: "检查",
  prescription: "处方",
  symptom: "症状记录",
};

export const INDICATOR_STATUS_LABELS: Record<IndicatorStatus, string> = {
  normal: "正常",
  high: "偏高",
  low: "偏低",
  abnormal: "异常",
};

export const INDICATOR_CATEGORIES = [
  "体格检查",
  "血常规",
  "肝功能",
  "肾功能",
  "血脂",
  "血糖",
  "甲状腺",
  "尿常规",
  "肿瘤标志物",
  "心血管",
  "电解质",
  "影像检查",
  "其他",
] as const;

export const RELATIONS = [
  "本人",
  "配偶",
  "父亲",
  "母亲",
  "儿子",
  "女儿",
  "爷爷",
  "奶奶",
  "外公",
  "外婆",
  "其他",
] as const;

export const BLOOD_TYPES = ["A型", "B型", "AB型", "O型", "未知"] as const;

export const BODY_PARTS = [
  "头部",
  "眼睛",
  "耳朵",
  "鼻子",
  "喉咙",
  "胸部",
  "腹部",
  "背部",
  "手臂",
  "腿部",
  "关节",
  "皮肤",
  "全身",
] as const;

export const COMMON_SYMPTOMS = [
  "头痛",
  "发烧",
  "咳嗽",
  "流鼻涕",
  "喉咙痛",
  "胃痛",
  "恶心",
  "腹泻",
  "便秘",
  "疲劳",
  "失眠",
  "头晕",
  "皮疹",
  "过敏",
] as const;

export function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export function calcAge(birthday: string | null): string | null {
  if (!birthday) return null;
  const dob = new Date(birthday);
  if (Number.isNaN(dob.getTime())) return null;
  const now = new Date();
  let age = now.getFullYear() - dob.getFullYear();
  const m = now.getMonth() - dob.getMonth();
  if (m < 0 || (m === 0 && now.getDate() < dob.getDate())) age -= 1;
  return age >= 0 ? `${age}岁` : null;
}

export function statusBadgeVariant(
  status: IndicatorStatus,
): "success" | "danger" | "info" | "warning" {
  switch (status) {
    case "high":
      return "danger";
    case "low":
      return "info";
    case "abnormal":
      return "warning";
    default:
      return "success";
  }
}

export function formatIndicatorValue(valueText: string, unit?: string | null): string {
  const text = valueText.trim();
  const u = unit?.trim();
  return u ? `${text} ${u}` : text;
}

export function isLongIndicatorValue(valueText: string, unit?: string | null): boolean {
  const formatted = formatIndicatorValue(valueText, unit);
  return formatted.includes("\n") || formatted.length > 16;
}
