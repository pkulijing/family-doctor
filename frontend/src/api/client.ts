import type {
  AIParseResult,
  AISettings,
  AISettingsUpdate,
  AITestResult,
  HealthInfo,
  Indicator,
  IndicatorInput,
  IndicatorTrend,
  MedicalRecord,
  MedicalRecordDetail,
  Medication,
  Member,
  MemberIndicatorsSummary,
  MemberPayload,
  SymptomLog,
} from "@/types";

export class ApiError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

interface RequestOptions extends RequestInit {
  timeoutMs?: number;
}

async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { timeoutMs = 30000, headers, ...init } = options;
  const controller = new AbortController();
  const timer = window.setTimeout(() => controller.abort(), timeoutMs);

  try {
    const isFormData = init.body instanceof FormData;
    const response = await fetch(`/api${path}`, {
      ...init,
      headers: isFormData
        ? headers
        : {
            "Content-Type": "application/json",
            ...headers,
          },
      signal: controller.signal,
    });

    if (!response.ok) {
      let detail = `请求失败 (${response.status})`;
      try {
        const errBody = (await response.json()) as { detail?: unknown; message?: unknown };
        if (typeof errBody.detail === "string" && errBody.detail) {
          detail = errBody.detail;
        } else if (typeof errBody.message === "string" && errBody.message) {
          detail = errBody.message;
        }
      } catch {
        // 保留默认状态描述
      }
      throw new ApiError(detail, response.status);
    }

    return (await response.json()) as T;
  } catch (err) {
    if (err instanceof ApiError) throw err;
    if (err instanceof DOMException && err.name === "AbortError") {
      throw new ApiError("请求超时，请稍后重试", 408);
    }
    throw new ApiError(err instanceof Error ? err.message : "网络请求失败", 0);
  } finally {
    window.clearTimeout(timer);
  }
}

function buildQuery(params: Record<string, string | undefined | null>): string {
  const sp = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v && v.trim() !== "") sp.set(k, v.trim());
  }
  const qs = sp.toString();
  return qs ? `?${qs}` : "";
}

export const healthApi = {
  get: () => request<HealthInfo>("/health"),
};

export const membersApi = {
  list: () => request<Member[]>("/members"),
  get: (id: string) => request<Member>(`/members/${encodeURIComponent(id)}`),
  create: (data: MemberPayload) =>
    request<Member>("/members", { method: "POST", body: JSON.stringify(data) }),
  update: (id: string, data: Partial<MemberPayload>) =>
    request<Member>(`/members/${encodeURIComponent(id)}`, {
      method: "PUT",
      body: JSON.stringify(data),
    }),
  delete: (id: string) =>
    request<{ deleted: boolean }>(`/members/${encodeURIComponent(id)}`, { method: "DELETE" }),
  getRecords: (id: string) =>
    request<MedicalRecord[]>(`/members/${encodeURIComponent(id)}/records`),
  getIndicators: (id: string) =>
    request<MemberIndicatorsSummary>(`/members/${encodeURIComponent(id)}/indicators`),
  getIndicatorTrend: (id: string, canonicalName: string) =>
    request<IndicatorTrend>(
      `/members/${encodeURIComponent(id)}/indicators/trend${buildQuery({ name: canonicalName })}`,
    ),
  getSymptoms: (id: string) => request<SymptomLog[]>(`/members/${encodeURIComponent(id)}/symptoms`),
  getMedications: (id: string) =>
    request<Medication[]>(`/members/${encodeURIComponent(id)}/medications`),
};

export const recordsApi = {
  list: (params?: { member_id?: string; type?: string; year?: string; q?: string }) =>
    request<MedicalRecord[]>(`/records${buildQuery(params ?? {})}`),
  get: (id: string) => request<MedicalRecordDetail>(`/records/${encodeURIComponent(id)}`),
  create: (formData: FormData) =>
    request<MedicalRecordDetail>("/records", {
      method: "POST",
      body: formData,
      timeoutMs: 120000,
    }),
  update: (id: string, formData: FormData) =>
    request<MedicalRecordDetail>(`/records/${encodeURIComponent(id)}`, {
      method: "PUT",
      body: formData,
      timeoutMs: 120000,
    }),
  delete: (id: string) =>
    request<{ deleted: boolean }>(`/records/${encodeURIComponent(id)}`, { method: "DELETE" }),
};

export const indicatorsApi = {
  list: (params?: {
    member_id?: string;
    record_id?: string;
    status?: string;
    category?: string;
    q?: string;
  }) => request<Indicator[]>(`/indicators${buildQuery(params ?? {})}`),
  create: (data: IndicatorInput & { record_id: string; member_id?: string }) =>
    request<Indicator>("/indicators", { method: "POST", body: JSON.stringify(data) }),
  update: (id: string, data: Partial<IndicatorInput>) =>
    request<Indicator>(`/indicators/${encodeURIComponent(id)}`, {
      method: "PUT",
      body: JSON.stringify(data),
    }),
  delete: (id: string) =>
    request<{ deleted: boolean }>(`/indicators/${encodeURIComponent(id)}`, { method: "DELETE" }),
};

export const symptomsApi = {
  list: (memberId?: string) =>
    request<SymptomLog[]>(`/symptoms${buildQuery({ member_id: memberId })}`),
  create: (data: {
    member_id: string;
    symptom: string;
    severity?: number | null;
    body_parts?: string[];
    description?: string | null;
    triggers?: string | null;
    relief_methods?: string | null;
    logged_at?: string | null;
  }) => request<SymptomLog>("/symptoms", { method: "POST", body: JSON.stringify(data) }),
  delete: (id: string) =>
    request<{ deleted: boolean }>(`/symptoms/${encodeURIComponent(id)}`, { method: "DELETE" }),
};

export const medicationsApi = {
  list: (memberId?: string) =>
    request<Medication[]>(`/medications${buildQuery({ member_id: memberId })}`),
  create: (data: {
    member_id: string;
    record_id?: string | null;
    name: string;
    dosage?: string | null;
    frequency?: string | null;
    start_date?: string | null;
    end_date?: string | null;
    notes?: string | null;
    is_active?: boolean;
  }) => request<Medication>("/medications", { method: "POST", body: JSON.stringify(data) }),
  update: (
    id: string,
    data: Partial<{
      record_id: string | null;
      name: string;
      dosage: string | null;
      frequency: string | null;
      start_date: string | null;
      end_date: string | null;
      notes: string | null;
      is_active: boolean;
    }>,
  ) =>
    request<Medication>(`/medications/${encodeURIComponent(id)}`, {
      method: "PUT",
      body: JSON.stringify(data),
    }),
  delete: (id: string) =>
    request<{ deleted: boolean }>(`/medications/${encodeURIComponent(id)}`, { method: "DELETE" }),
};

export const aiApi = {
  parseFiles: (files: File[]) => {
    const fd = new FormData();
    for (const f of files) fd.append("files", f);
    return request<AIParseResult>("/ai/parse", {
      method: "POST",
      body: fd,
      timeoutMs: 320000,
    });
  },
  parseRecord: (recordId: string) => {
    const fd = new FormData();
    fd.append("record_id", recordId);
    return request<AIParseResult>("/ai/parse", {
      method: "POST",
      body: fd,
      timeoutMs: 320000,
    });
  },
  test: (payload?: {
    base_url?: string;
    api_key?: string;
    model?: string;
    vision_model?: string;
    timeout_seconds?: number;
  }) =>
    request<AITestResult>("/ai/test", {
      method: "POST",
      body: JSON.stringify(payload ?? {}),
      timeoutMs: 25000,
    }),
};

export const settingsApi = {
  get: () => request<AISettings>("/settings"),
  update: (data: AISettingsUpdate) =>
    request<AISettings>("/settings", { method: "PUT", body: JSON.stringify(data) }),
};

export const backupApi = {
  dbUrl: "/api/backup/db",
  jsonUrl: "/api/backup/json",
};
