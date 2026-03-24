export interface Member {
  id: string;
  name: string;
  relation?: string;
  gender?: 'male' | 'female';
  birthday?: string;
  blood_type?: string;
  allergies?: string;
  chronic_diseases?: string;
  avatar?: string;
  created_at: string;
  updated_at: string;
}

export interface MedicalRecord {
  id: string;
  member_id: string;
  member_name?: string;
  type: 'prescription' | 'examination' | 'diagnosis' | 'report' | 'symptom';
  title?: string;
  hospital?: string;
  department?: string;
  doctor?: string;
  visit_date?: string;
  content?: string;
  ocr_raw?: string;
  images: string[];
  tags: string[];
  created_at: string;
  updated_at: string;
}

export interface SymptomLog {
  id: string;
  member_id: string;
  member_name?: string;
  symptom: string;
  severity?: number;
  body_parts?: string[];
  description?: string;
  triggers?: string;
  relief_methods?: string;
  logged_at: string;
  created_at: string;
}

export interface Medication {
  id: string;
  member_id: string;
  record_id?: string;
  name: string;
  dosage?: string;
  frequency?: string;
  start_date?: string;
  end_date?: string;
  notes?: string;
  is_active: boolean;
  created_at: string;
}

export type RecordType = MedicalRecord['type'];

export const RECORD_TYPE_LABELS: Record<RecordType, string> = {
  prescription: '处方',
  examination: '检查',
  diagnosis: '诊断',
  report: '体检报告',
  symptom: '症状记录'
};

export const RELATIONS = ['本人', '配偶', '父亲', '母亲', '儿子', '女儿', '爷爷', '奶奶', '外公', '外婆', '其他'];

export const BLOOD_TYPES = ['A型', 'B型', 'AB型', 'O型', '未知'];
