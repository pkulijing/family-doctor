import axios from 'axios';
import type { Member, MedicalRecord, SymptomLog } from '../types';

const api = axios.create({
  baseURL: import.meta.env.VITE_API_URL || `http://${window.location.hostname}:3001/api`,
  timeout: 30000,
});

// 成员相关
export const memberApi = {
  getAll: () => api.get<{ success: boolean; data: Member[] }>('/members'),
  getById: (id: string) => api.get<{ success: boolean; data: Member }>(`/members/${id}`),
  create: (data: Partial<Member>) => api.post<{ success: boolean; data: Member }>('/members', data),
  update: (id: string, data: Partial<Member>) => api.put<{ success: boolean; data: Member }>(`/members/${id}`, data),
  delete: (id: string) => api.delete(`/members/${id}`),
  getRecords: (id: string) => api.get<{ success: boolean; data: MedicalRecord[] }>(`/members/${id}/records`),
  getSymptoms: (id: string) => api.get<{ success: boolean; data: SymptomLog[] }>(`/members/${id}/symptoms`),
};

// 医疗记录相关
export const recordApi = {
  getAll: (params?: { type?: string; member_id?: string }) =>
    api.get<{ success: boolean; data: MedicalRecord[] }>('/records', { params }),
  getById: (id: string) => api.get<{ success: boolean; data: MedicalRecord }>(`/records/${id}`),
  create: (data: FormData) => api.post<{ success: boolean; data: MedicalRecord }>('/records', data, {
    headers: { 'Content-Type': 'multipart/form-data' },
  }),
  update: (id: string, data: FormData) => api.put<{ success: boolean; data: MedicalRecord }>(`/records/${id}`, data, {
    headers: { 'Content-Type': 'multipart/form-data' },
  }),
  delete: (id: string) => api.delete(`/records/${id}`),
};

// 症状日志相关
export const symptomApi = {
  getAll: (memberId?: string) =>
    api.get<{ success: boolean; data: SymptomLog[] }>('/symptoms', { params: { member_id: memberId } }),
  create: (data: Partial<SymptomLog>) => api.post<{ success: boolean; data: SymptomLog }>('/symptoms', data),
  delete: (id: string) => api.delete(`/symptoms/${id}`),
};

export default api;
