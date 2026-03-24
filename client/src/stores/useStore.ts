import { create } from 'zustand';
import type { Member, MedicalRecord, SymptomLog } from '../types';
import { memberApi, recordApi, symptomApi } from '../api';

interface AppState {
  // 成员
  members: Member[];
  currentMember: Member | null;
  loadingMembers: boolean;
  fetchMembers: () => Promise<void>;
  setCurrentMember: (member: Member | null) => void;
  addMember: (data: Partial<Member>) => Promise<Member>;
  updateMember: (id: string, data: Partial<Member>) => Promise<void>;
  deleteMember: (id: string) => Promise<void>;

  // 医疗记录
  records: MedicalRecord[];
  loadingRecords: boolean;
  fetchRecords: (params?: { type?: string; member_id?: string }) => Promise<void>;
  addRecord: (data: FormData) => Promise<MedicalRecord>;
  deleteRecord: (id: string) => Promise<void>;

  // 症状日志
  symptoms: SymptomLog[];
  loadingSymptoms: boolean;
  fetchSymptoms: (memberId?: string) => Promise<void>;
  addSymptom: (data: Partial<SymptomLog>) => Promise<SymptomLog>;
  deleteSymptom: (id: string) => Promise<void>;
}

export const useStore = create<AppState>((set, get) => ({
  // 成员状态
  members: [],
  currentMember: null,
  loadingMembers: false,

  fetchMembers: async () => {
    set({ loadingMembers: true });
    try {
      const res = await memberApi.getAll();
      set({ members: res.data.data });
    } finally {
      set({ loadingMembers: false });
    }
  },

  setCurrentMember: (member) => set({ currentMember: member }),

  addMember: async (data) => {
    const res = await memberApi.create(data);
    set((state) => ({ members: [...state.members, res.data.data] }));
    return res.data.data;
  },

  updateMember: async (id, data) => {
    const res = await memberApi.update(id, data);
    set((state) => ({
      members: state.members.map((m) => (m.id === id ? res.data.data : m)),
      currentMember: state.currentMember?.id === id ? res.data.data : state.currentMember,
    }));
  },

  deleteMember: async (id) => {
    await memberApi.delete(id);
    set((state) => ({
      members: state.members.filter((m) => m.id !== id),
      currentMember: state.currentMember?.id === id ? null : state.currentMember,
    }));
  },

  // 医疗记录状态
  records: [],
  loadingRecords: false,

  fetchRecords: async (params) => {
    set({ loadingRecords: true });
    try {
      const res = await recordApi.getAll(params);
      set({ records: res.data.data });
    } finally {
      set({ loadingRecords: false });
    }
  },

  addRecord: async (data) => {
    const res = await recordApi.create(data);
    set((state) => ({ records: [res.data.data, ...state.records] }));
    return res.data.data;
  },

  deleteRecord: async (id) => {
    await recordApi.delete(id);
    set((state) => ({ records: state.records.filter((r) => r.id !== id) }));
  },

  // 症状日志状态
  symptoms: [],
  loadingSymptoms: false,

  fetchSymptoms: async (memberId) => {
    set({ loadingSymptoms: true });
    try {
      const res = await symptomApi.getAll(memberId);
      set({ symptoms: res.data.data });
    } finally {
      set({ loadingSymptoms: false });
    }
  },

  addSymptom: async (data) => {
    const res = await symptomApi.create(data);
    set((state) => ({ symptoms: [res.data.data, ...state.symptoms] }));
    return res.data.data;
  },

  deleteSymptom: async (id) => {
    await symptomApi.delete(id);
    set((state) => ({ symptoms: state.symptoms.filter((s) => s.id !== id) }));
  },
}));
