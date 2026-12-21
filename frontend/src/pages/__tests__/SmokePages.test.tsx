import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("pdfjs-dist/build/pdf.worker.min.mjs?url", () => ({
  default: "/mock-pdf.worker.mjs",
}));
vi.mock("pdfjs-dist", () => ({
  GlobalWorkerOptions: { workerSrc: "" },
  getDocument: vi.fn(),
}));

import { AppShell } from "@/components/AppShell";
import { ThemeProvider } from "@/components/theme-provider";
import { BatchImportPage } from "@/pages/BatchImportPage";
import { HomePage } from "@/pages/HomePage";
import { IndicatorsPage } from "@/pages/IndicatorsPage";
import { MemberDetailPage } from "@/pages/MemberDetailPage";
import { RecordDetailPage } from "@/pages/RecordDetailPage";
import { RecordFormPage } from "@/pages/RecordFormPage";
import { RecordsPage } from "@/pages/RecordsPage";
import { SettingsPage } from "@/pages/SettingsPage";

const mockMembers = [
  {
    id: "m1",
    name: "张三",
    relation: "本人",
    gender: "male",
    birthday: "1990-01-01",
    blood_type: "A型",
    allergies: null,
    chronic_diseases: null,
    avatar: null,
    created_at: "2026-01-01",
    updated_at: "2026-01-01",
    record_count: 1,
    abnormal_count: 1,
  },
];

const mockRecords = [
  {
    id: "r1",
    member_id: "m1",
    member_name: "张三",
    type: "report",
    title: "2026年度体检报告",
    hospital: "协和医院",
    department: "体检中心",
    doctor: null,
    visit_date: "2026-04-10",
    content: null,
    ai_summary: "空腹血糖偏高",
    ocr_raw: null,
    attachments: [],
    tags: [],
    indicator_count: 1,
    abnormal_count: 1,
    created_at: "2026-04-10",
    updated_at: "2026-04-10",
  },
];

const mockAbnormal = [
  {
    id: "i1",
    record_id: "r1",
    member_id: "m1",
    member_name: "张三",
    record_title: "2026年度体检报告",
    hospital: "协和医院",
    category: "血糖",
    name: "空腹血糖",
    canonical_name: "空腹血糖 (GLU)",
    code: "GLU",
    value_num: 6.8,
    value_text: "6.8",
    unit: "mmol/L",
    ref_low: 3.9,
    ref_high: 6.1,
    ref_range: "3.9-6.1",
    status: "high",
    measured_at: "2026-04-10",
    notes: null,
    created_at: "2026-04-10",
  },
];

const mockIndicatorSummary = {
  member_id: "m1",
  total_count: 1,
  abnormal_count: 1,
  categories: ["血糖"],
  abnormal: mockAbnormal,
  groups: [{ category: "血糖", items: mockAbnormal }],
};

beforeEach(() => {
  if (!URL.createObjectURL) {
    URL.createObjectURL = vi.fn(() => "blob:mock-preview");
  }
  if (!URL.revokeObjectURL) {
    URL.revokeObjectURL = vi.fn();
  }
  globalThis.fetch = vi.fn(async (input: RequestInfo | URL) => {
    const url = String(input);
    let body: unknown = [];
    if (url.startsWith("/api/members/m1/indicators/trend")) {
      body = {
        member_id: "m1",
        canonical_name: "空腹血糖 (GLU)",
        code: "GLU",
        category: "血糖",
        unit: "mmol/L",
        points: [
          {
            id: "i1",
            record_id: "r1",
            record_title: "2026年度体检报告",
            hospital: "协和医院",
            measured_at: "2026-04-10",
            value_num: 6.8,
            value_text: "6.8",
            unit: "mmol/L",
            ref_low: 3.9,
            ref_high: 6.1,
            ref_range: "3.9-6.1",
            status: "high",
            notes: null,
          },
        ],
      };
    } else if (url.startsWith("/api/members/m1/indicators")) {
      body = mockIndicatorSummary;
    } else if (url.startsWith("/api/members")) {
      body = mockMembers;
    } else if (url.startsWith("/api/records/r1")) {
      body = { ...mockRecords[0], indicators: mockAbnormal };
    } else if (url.startsWith("/api/records")) {
      body = mockRecords;
    } else if (url.startsWith("/api/settings")) {
      body = {
        base_url: "https://api.openai.com/v1",
        model: "gpt-4o-mini",
        vision_model: "",
        timeout_seconds: 90,
        max_pdf_pages: 12,
        has_api_key: true,
        api_key_masked: "sk-****1234",
        configured: true,
      };
    } else if (url.startsWith("/api/health")) {
      body = {
        status: "ok",
        db_ok: true,
        ai_configured: true,
        data_dir: "/app/data",
      };
    }
    return new Response(JSON.stringify(body), {
      status: 200,
      headers: { "Content-Type": "application/json" },
    });
  }) as unknown as typeof fetch;
});

function renderPage(ui: React.ReactElement, initialEntry = "/") {
  return render(
    <ThemeProvider>
      <MemoryRouter initialEntries={[initialEntry]}>
        <Routes>
          <Route path="*" element={ui} />
        </Routes>
      </MemoryRouter>
    </ThemeProvider>,
  );
}

describe("核心页面冒烟渲染", () => {
  it("HomePage 渲染成员卡片与异常提醒", async () => {
    renderPage(<HomePage />);
    await waitFor(() => expect(screen.getByText("家庭健康总览")).toBeInTheDocument());
    expect(screen.getByText("张三")).toBeInTheDocument();
    expect(screen.getByText("空腹血糖 (GLU)")).toBeInTheDocument();
  });

  it("RecordsPage 渲染筛选条与体检报告列表", async () => {
    renderPage(<RecordsPage />);
    await waitFor(() => expect(screen.getByText("2026年度体检报告")).toBeInTheDocument());
    expect(screen.getByLabelText("关键词")).toBeInTheDocument();
  });

  it("RecordFormPage 默认进入 AI 自动识别入库，选文件后自动入库并跳转详情横幅", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      let body: unknown = [];
      if (url === "/api/ai/import" && init?.method === "POST") {
        body = {
          status: "created",
          member_action: "matched",
          warnings: [],
          parsed: {
            type: "report",
            patient_name: "张三",
            matched_member_id: "m1",
            matched_member_name: "张三",
            title: "2026年度体检报告",
            hospital: "协和医院",
            department: "体检中心",
            doctor: null,
            visit_date: "2026-04-10",
            ai_summary: "空腹血糖偏高",
            content: null,
            ocr_raw: "",
            indicators: mockAbnormal,
            warnings: [],
          },
          record: { ...mockRecords[0], indicators: mockAbnormal },
        };
      } else if (url.startsWith("/api/records/r1")) {
        body = { ...mockRecords[0], indicators: mockAbnormal };
      } else if (url.startsWith("/api/members")) {
        body = mockMembers;
      } else if (url.startsWith("/api/health")) {
        body = { status: "ok", db_ok: true, ai_configured: true, data_dir: "/app/data" };
      }
      return new Response(JSON.stringify(body), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    });
    globalThis.fetch = fetchMock as unknown as typeof fetch;

    const { container } = render(
      <ThemeProvider>
        <MemoryRouter initialEntries={["/records/add"]}>
          <Routes>
            <Route path="/records/add" element={<RecordFormPage />} />
            <Route path="/records/:id" element={<RecordDetailPage />} />
          </Routes>
        </MemoryRouter>
      </ThemeProvider>,
    );

    await waitFor(() => expect(screen.getByText("上传体检报告 / 添加记录")).toBeInTheDocument());
    expect(screen.getByLabelText("归属成员（选填）")).toHaveValue("");

    const fileInput = container.querySelector("#ai-import-files") as HTMLInputElement;
    expect(fileInput).not.toBeNull();
    const pdfFile = new File(["%PDF-1.4"], "report.pdf", { type: "application/pdf" });
    fireEvent.change(fileInput, { target: { files: [pdfFile] } });

    await waitFor(() =>
      expect(screen.getByText(/AI 自动识别入库成功：已自动匹配成员「张三」/)).toBeInTheDocument(),
    );
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/ai/import",
      expect.objectContaining({ method: "POST" }),
    );
  });

  it("RecordFormPage AI 识别未检出姓名时显示精简选成员卡并支持切换手动录入", async () => {
    globalThis.fetch = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      let body: unknown = [];
      if (url === "/api/ai/import" && init?.method === "POST") {
        body = {
          status: "needs_member",
          member_action: "needs_selection",
          record: null,
          warnings: [],
          parsed: {
            type: "report",
            patient_name: null,
            title: "无姓名体检报告",
            hospital: "市一医院",
            department: null,
            doctor: null,
            visit_date: "2026-04-12",
            ai_summary: null,
            content: null,
            ocr_raw: "",
            indicators: mockAbnormal,
            warnings: [],
          },
        };
      } else if (url === "/api/records" && init?.method === "POST") {
        body = { ...mockRecords[0], id: "r2", title: "无姓名体检报告", indicators: mockAbnormal };
      } else if (url.startsWith("/api/records/r2")) {
        body = { ...mockRecords[0], id: "r2", title: "无姓名体检报告", indicators: mockAbnormal };
      } else if (url.startsWith("/api/members")) {
        body = mockMembers;
      } else if (url.startsWith("/api/health")) {
        body = { status: "ok", db_ok: true, ai_configured: true, data_dir: "/app/data" };
      }
      return new Response(JSON.stringify(body), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    }) as unknown as typeof fetch;

    const { container } = render(
      <ThemeProvider>
        <MemoryRouter initialEntries={["/records/add"]}>
          <Routes>
            <Route path="/records/add" element={<RecordFormPage />} />
            <Route path="/records/:id" element={<RecordDetailPage />} />
          </Routes>
        </MemoryRouter>
      </ThemeProvider>,
    );

    await waitFor(() => expect(screen.getByText("上传体检报告 / 添加记录")).toBeInTheDocument());
    const fileInput = container.querySelector("#ai-import-files") as HTMLInputElement;
    const pdfFile = new File(["%PDF-1.4"], "noname.pdf", { type: "application/pdf" });
    fireEvent.change(fileInput, { target: { files: [pdfFile] } });

    await waitFor(() =>
      expect(screen.getByText("报告已识别完成，请选择归属成员直接入库")).toBeInTheDocument(),
    );
    expect(screen.queryByText("结构化体检指标")).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /张三/ }));
    await waitFor(() => expect(screen.getByText(/AI 自动识别入库成功/)).toBeInTheDocument());
    expect(screen.getByText("无姓名体检报告")).toBeInTheDocument();
  });

  it("RecordFormPage 支持手动录入切换及未配置 AI 提示", async () => {
    globalThis.fetch = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      let body: unknown = [];
      if (url.startsWith("/api/members")) {
        body = mockMembers;
      } else if (url.startsWith("/api/health")) {
        body = { status: "ok", db_ok: true, ai_configured: false, data_dir: "/app/data" };
      }
      return new Response(JSON.stringify(body), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    }) as unknown as typeof fetch;

    renderPage(<RecordFormPage />, "/records/add");
    await waitFor(() => expect(screen.getByText(/尚未配置 AI 接口/)).toBeInTheDocument());
    fireEvent.click(screen.getByRole("button", { name: "切换为手动录入" }));
    await waitFor(() => expect(screen.getByLabelText("家庭成员")).toBeInTheDocument());
    expect(screen.getByRole("button", { name: "AI 智能识别" })).toBeInTheDocument();
  });

  it("RecordFormPage 多文件自动创建后台批次并跳转进度页", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      let body: unknown = [];
      if (url === "/api/ai/batches" && init?.method === "POST") {
        body = {
          id: "b1",
          status: "queued",
          merge_same_visit: true,
          total_count: 0,
          pending_count: 0,
          processing_count: 0,
          completed_count: 0,
          needs_member_count: 0,
          failed_count: 0,
          merged_count: 0,
          created_at: "2026-04-12 10:00:00",
          updated_at: "2026-04-12 10:00:00",
        };
      } else if (url === "/api/ai/batches/b1/files" && init?.method === "POST") {
        body = { batch: { id: "b1" }, added_tasks: [], rejected: [] };
      } else if (url === "/api/ai/batches/b1") {
        body = {
          id: "b1",
          status: "completed",
          merge_same_visit: true,
          total_count: 2,
          pending_count: 0,
          processing_count: 0,
          completed_count: 2,
          needs_member_count: 0,
          failed_count: 0,
          merged_count: 1,
          created_at: "2026-04-12 10:00:00",
          updated_at: "2026-04-12 10:00:00",
          tasks: [],
        };
      } else if (url.startsWith("/api/ai/batches")) {
        body = [];
      } else if (url.startsWith("/api/members")) {
        body = mockMembers;
      } else if (url.startsWith("/api/health")) {
        body = { status: "ok", db_ok: true, ai_configured: true, data_dir: "/app/data" };
      }
      return new Response(JSON.stringify(body), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    });
    globalThis.fetch = fetchMock as unknown as typeof fetch;

    const { container } = render(
      <ThemeProvider>
        <MemoryRouter initialEntries={["/records/add"]}>
          <Routes>
            <Route path="/records/add" element={<RecordFormPage />} />
            <Route path="/records/batch/:batchId" element={<BatchImportPage />} />
          </Routes>
        </MemoryRouter>
      </ThemeProvider>,
    );

    await waitFor(() => expect(screen.getByText("上传体检报告 / 添加记录")).toBeInTheDocument());
    const fileInput = container.querySelector("#ai-import-files") as HTMLInputElement;
    const f1 = new File(["img1"], "a.png", { type: "image/png" });
    const f2 = new File(["img2"], "b.png", { type: "image/png" });
    fireEvent.change(fileInput, { target: { files: [f1, f2] } });

    await waitFor(() => expect(screen.getByText("批量导入历史单据")).toBeInTheDocument());
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/ai/batches",
      expect.objectContaining({ method: "POST" }),
    );
  });

  it("BatchImportPage 支持同名一键新建归档、已合并标记与失败重试", async () => {
    const baseBatch = {
      id: "b1",
      status: "completed" as const,
      merge_same_visit: true,
      explicit_member_id: null,
      explicit_member_name: null,
      total_count: 4,
      pending_count: 0,
      processing_count: 0,
      completed_count: 1,
      needs_member_count: 2,
      failed_count: 1,
      merged_count: 1,
      created_at: "2026-04-12 10:00:00",
      updated_at: "2026-04-12 10:05:00",
      tasks: [
        {
          id: "t1",
          batch_id: "b1",
          original_name: "wf1.png",
          attachment: {
            id: "a1",
            filename: "wf1.png",
            url: "/uploads/wf1.png",
            original_name: "wf1.png",
            mime_type: "image/png",
            size: 1024,
            kind: "image" as const,
          },
          status: "needs_member" as const,
          record_id: null,
          record_title: "皮肤科病历",
          member_id: null,
          member_name: null,
          visit_date: "2025-06-20",
          hospital: "天坛医院",
          record_type: "diagnosis" as const,
          indicator_count: 0,
          merged_into_existing: false,
          member_action: "needs_selection",
          patient_name: "王芳",
          patient_gender: "female" as const,
          ai_summary: "皮炎",
          warnings: [],
          error_message: null,
          created_at: "2026-04-12 10:00:00",
          updated_at: "2026-04-12 10:01:00",
        },
        {
          id: "t2",
          batch_id: "b1",
          original_name: "wf2.png",
          attachment: {
            id: "a2",
            filename: "wf2.png",
            url: "/uploads/wf2.png",
            original_name: "wf2.png",
            mime_type: "image/png",
            size: 1024,
            kind: "image" as const,
          },
          status: "needs_member" as const,
          record_id: null,
          record_title: "皮肤科处方",
          member_id: null,
          member_name: null,
          visit_date: "2025-06-20",
          hospital: "天坛医院",
          record_type: "prescription" as const,
          indicator_count: 0,
          merged_into_existing: false,
          member_action: "needs_selection",
          patient_name: "王芳",
          patient_gender: "female" as const,
          ai_summary: null,
          warnings: [],
          error_message: null,
          created_at: "2026-04-12 10:00:00",
          updated_at: "2026-04-12 10:01:00",
        },
        {
          id: "t3",
          batch_id: "b1",
          original_name: "ok.png",
          attachment: {
            id: "a3",
            filename: "ok.png",
            url: "/uploads/ok.png",
            original_name: "ok.png",
            mime_type: "image/png",
            size: 1024,
            kind: "image" as const,
          },
          status: "completed" as const,
          record_id: "r1",
          record_title: "2026年度体检报告",
          member_id: "m1",
          member_name: "张三",
          visit_date: "2026-04-10",
          hospital: "协和医院",
          record_type: "report" as const,
          indicator_count: 3,
          merged_into_existing: true,
          member_action: "matched",
          patient_name: "张三",
          patient_gender: "male" as const,
          ai_summary: null,
          warnings: [],
          error_message: null,
          created_at: "2026-04-12 10:00:00",
          updated_at: "2026-04-12 10:01:00",
        },
        {
          id: "t4",
          batch_id: "b1",
          original_name: "bad.png",
          attachment: {
            id: "a4",
            filename: "bad.png",
            url: "/uploads/bad.png",
            original_name: "bad.png",
            mime_type: "image/png",
            size: 1024,
            kind: "image" as const,
          },
          status: "failed" as const,
          record_id: null,
          record_title: null,
          member_id: null,
          member_name: null,
          visit_date: null,
          hospital: null,
          record_type: null,
          indicator_count: 0,
          merged_into_existing: false,
          member_action: null,
          patient_name: null,
          patient_gender: null,
          ai_summary: null,
          warnings: [],
          error_message: "AI 接口超时",
          created_at: "2026-04-12 10:00:00",
          updated_at: "2026-04-12 10:01:00",
        },
      ],
    };

    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      let body: unknown = [];
      if (url === "/api/ai/batches/b1/tasks/t1/assign-member" && init?.method === "POST") {
        body = {
          assigned_count: 2,
          batch: {
            ...baseBatch,
            completed_count: 3,
            needs_member_count: 0,
            tasks: baseBatch.tasks.map((t) =>
              t.id === "t1" || t.id === "t2"
                ? { ...t, status: "completed", member_name: "王芳" }
                : t,
            ),
          },
        };
      } else if (url === "/api/ai/batches/b1") {
        body = baseBatch;
      } else if (url.startsWith("/api/ai/batches")) {
        body = [baseBatch];
      } else if (url.startsWith("/api/members")) {
        body = mockMembers;
      } else if (url.startsWith("/api/health")) {
        body = { status: "ok", db_ok: true, ai_configured: true, data_dir: "/app/data" };
      }
      return new Response(JSON.stringify(body), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    });
    globalThis.fetch = fetchMock as unknown as typeof fetch;

    render(
      <ThemeProvider>
        <MemoryRouter initialEntries={["/records/batch/b1"]}>
          <Routes>
            <Route path="/records/batch/:batchId" element={<BatchImportPage />} />
          </Routes>
        </MemoryRouter>
      </ThemeProvider>,
    );

    await waitFor(() => expect(screen.getByText("批量导入历史单据")).toBeInTheDocument());
    expect(screen.getByText("已合并至同次就诊")).toBeInTheDocument();
    expect(screen.getByText("AI 接口超时")).toBeInTheDocument();

    const bulkBtn = screen.getByRole("button", { name: "新建「王芳」并归档全部 2 项" });
    fireEvent.click(bulkBtn);
    await waitFor(() =>
      expect(fetchMock).toHaveBeenCalledWith(
        "/api/ai/batches/b1/tasks/t1/assign-member",
        expect.objectContaining({
          method: "POST",
          body: JSON.stringify({
            new_member_name: "王芳",
            new_member_gender: "female",
            apply_to_same_name: true,
          }),
        }),
      ),
    );
  });

  it("IndicatorsPage 渲染指标列表与趋势图", async () => {
    renderPage(<IndicatorsPage />, "/indicators");
    await waitFor(() => expect(screen.getByText("健康指标与趋势")).toBeInTheDocument());
    await waitFor(() => expect(screen.getByTestId("trend-selected-detail")).toBeInTheDocument());
  });

  it("IndicatorsPage 支持三栏分流切换（常规体检 / 专科随访 / 单次就诊检查）并展示来源徽章", async () => {
    const checkupItem = {
      ...mockAbnormal[0],
      id: "c1",
      canonical_name: "左眼矫正视力",
      name: "左眼矫正视力",
      category: "眼科检查",
      value_num: 0.8,
      value_text: "0.8",
      unit: null,
      status: "normal",
      record_type: "diagnosis",
      record_count: 3,
      report_count: 1,
      visit_count: 2,
    };
    const followupOnlyItem = {
      ...mockAbnormal[0],
      id: "f1",
      canonical_name: "角膜后沉着物 (KP)",
      name: "KP",
      category: "眼科检查",
      value_num: null,
      value_text: "(-)",
      unit: null,
      status: "normal",
      record_type: "diagnosis",
      record_count: 2,
      report_count: 0,
      visit_count: 2,
    };
    const visitOnceItem = {
      ...mockAbnormal[0],
      id: "v1",
      canonical_name: "左胁腹压痛",
      name: "左胁腹压痛",
      category: "体格检查",
      value_num: null,
      value_text: "阳性",
      unit: null,
      status: "abnormal",
      record_type: "diagnosis",
      record_count: 1,
      report_count: 0,
      visit_count: 1,
    };

    globalThis.fetch = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      let body: unknown = [];
      if (url.startsWith("/api/members/m1/indicators/trend")) {
        body = {
          member_id: "m1",
          canonical_name: "左眼矫正视力",
          code: null,
          category: "眼科检查",
          value_type: "numeric",
          unit: null,
          points: [
            {
              id: "pt-r",
              record_id: "r1",
              record_title: "2025年度体检",
              record_type: "report",
              hospital: "爱康国宾",
              measured_at: "2025-11-01",
              value_num: 1.0,
              value_text: "1.0",
              unit: null,
              ref_low: null,
              ref_high: null,
              ref_range: null,
              status: "normal",
              notes: null,
            },
            {
              id: "pt-d",
              record_id: "r2",
              record_title: "眼科门诊病历",
              record_type: "diagnosis",
              hospital: "北医三院",
              measured_at: "2026-03-10",
              value_num: 0.8,
              value_text: "0.8",
              unit: null,
              ref_low: null,
              ref_high: null,
              ref_range: null,
              status: "normal",
              notes: null,
            },
          ],
        };
      } else if (url.startsWith("/api/members/m1/indicators")) {
        body = {
          member_id: "m1",
          total_count: 3,
          abnormal_count: 0,
          categories: ["眼科检查", "体格检查"],
          abnormal: [],
          groups: [
            { category: "眼科检查", items: [checkupItem, followupOnlyItem] },
            { category: "体格检查", items: [visitOnceItem] },
          ],
          checkup_count: 1,
          followup_count: 2,
          visit_once_count: 1,
          checkup_groups: [{ category: "眼科检查", items: [checkupItem] }],
          followup_groups: [{ category: "眼科检查", items: [checkupItem, followupOnlyItem] }],
          visit_once_groups: [{ category: "体格检查", items: [visitOnceItem] }],
        };
      } else if (url.startsWith("/api/members")) {
        body = mockMembers;
      }
      return new Response(JSON.stringify(body), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    }) as unknown as typeof fetch;

    renderPage(<IndicatorsPage />, "/indicators");
    await waitFor(() =>
      expect(screen.getByRole("tab", { name: "常规体检 (1)" })).toBeInTheDocument(),
    );
    expect(screen.getByText("体检+门诊")).toBeInTheDocument();
    await waitFor(() =>
      expect(screen.getByText("实心点：体检 · 虚线环：门诊复查")).toBeInTheDocument(),
    );

    const followupTab = screen.getByRole("tab", { name: "专科随访 (2)" });
    fireEvent.mouseDown(followupTab);
    fireEvent.click(followupTab);
    await waitFor(() => expect(screen.getByText("角膜后沉着物 (KP)")).toBeInTheDocument());

    const onceTab = screen.getByRole("tab", { name: "单次就诊检查 (1)" });
    fireEvent.mouseDown(onceTab);
    fireEvent.click(onceTab);
    await waitFor(() => expect(screen.getByText("左胁腹压痛")).toBeInTheDocument());
  });

  it("SettingsPage 渲染 AI 设置、主题与备份下载", async () => {
    renderPage(<SettingsPage />, "/settings");
    await waitFor(() => expect(screen.getByText("系统设置")).toBeInTheDocument());
    expect(screen.getByLabelText("接口地址（Base URL）")).toHaveValue("https://api.openai.com/v1");
    expect(screen.getByLabelText("API Key")).toHaveValue("");
    expect(screen.getByLabelText("API Key")).toHaveAttribute(
      "placeholder",
      expect.stringContaining("sk-****1234"),
    );
    expect(screen.getByText("下载 SQLite 热备份 (.db)")).toBeInTheDocument();
  });

  it("RecordDetailPage 渲染记录详情与结构化指标", async () => {
    render(
      <ThemeProvider>
        <MemoryRouter initialEntries={["/records/r1"]}>
          <Routes>
            <Route path="/records/:id" element={<RecordDetailPage />} />
          </Routes>
        </MemoryRouter>
      </ThemeProvider>,
    );
    await waitFor(() => expect(screen.getByText("2026年度体检报告")).toBeInTheDocument());
    expect(screen.getByText("空腹血糖 (GLU)")).toBeInTheDocument();
  });

  it("HomePage 长文本影像指标与超 6 项异常正确截断并显示总数", async () => {
    const longProstate =
      "前列腺形态大小正常，轮廓光整，实质回声不均匀，内可见点状强回声灶，CDFI 未见明显异常血流信号";
    const longSpine =
      "颈椎生理曲度变直，排列尚整齐，未见明显脱位征象，诸椎体边缘骨质未见明显增生，椎间隙未见明显变窄";
    const abnormalItems = Array.from({ length: 8 }, (_, idx) => ({
      ...mockAbnormal[0],
      id: `ab-${idx}`,
      category: idx < 2 ? "影像检查" : "血糖",
      name: idx === 0 ? "前列腺彩超" : idx === 1 ? "颈椎 DR" : `异常指标 ${idx + 1}`,
      canonical_name: idx === 0 ? "前列腺彩超" : idx === 1 ? "颈椎 DR" : `异常指标 ${idx + 1}`,
      value_num: idx < 2 ? null : 7 + idx * 0.1,
      value_text: idx === 0 ? longProstate : idx === 1 ? longSpine : `${7 + idx * 0.1}`,
      unit: idx < 2 ? null : "mmol/L",
      status: idx < 2 ? "abnormal" : "high",
    }));

    globalThis.fetch = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      let body: unknown = [];
      if (url.startsWith("/api/members/m1/indicators")) {
        body = {
          member_id: "m1",
          total_count: 8,
          abnormal_count: 8,
          categories: ["影像检查", "血糖"],
          abnormal: abnormalItems,
          groups: [{ category: "影像检查", items: abnormalItems }],
        };
      } else if (url.startsWith("/api/members")) {
        body = [{ ...mockMembers[0], abnormal_count: 8 }];
      } else if (url.startsWith("/api/records")) {
        body = [{ ...mockRecords[0], abnormal_count: 8 }];
      }
      return new Response(JSON.stringify(body), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    }) as unknown as typeof fetch;

    renderPage(<HomePage />);
    await waitFor(() =>
      expect(screen.getByText("最近异常指标提醒（共 8 项，展示前 6 项）")).toBeInTheDocument(),
    );
    const viewAllLink = screen.getAllByRole("link", { name: /查看全部/ })[0];
    expect(viewAllLink).toHaveAttribute("href", "/indicators?only_abnormal=1");

    const prostateText = screen.getByText(longProstate);
    expect(prostateText).toHaveClass("line-clamp-2");
    const prostateCard = prostateText.closest("a");
    expect(prostateCard).toHaveClass("overflow-hidden");
    expect(screen.getByText("前列腺彩超")).toBeInTheDocument();
  });

  it("IndicatorsPage 支持 only_abnormal=1 初始化并完整展示长影像描述", async () => {
    const longDesc = "前列腺形态大小正常，轮廓光整，实质回声不均匀，内可见点状强回声灶";
    const items = [
      {
        ...mockAbnormal[0],
        id: "img-1",
        category: "影像检查",
        name: "前列腺彩超",
        canonical_name: "前列腺彩超",
        value_num: null,
        value_text: longDesc,
        unit: null,
        status: "abnormal",
      },
      {
        ...mockAbnormal[0],
        id: "norm-1",
        category: "血常规",
        name: "白细胞计数",
        canonical_name: "白细胞计数 (WBC)",
        value_num: 6.2,
        value_text: "6.2",
        unit: "10^9/L",
        status: "normal",
      },
    ];

    globalThis.fetch = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      let body: unknown = [];
      if (url.startsWith("/api/members/m1/indicators/trend")) {
        body = {
          member_id: "m1",
          canonical_name: "前列腺彩超",
          code: null,
          category: "影像检查",
          unit: null,
          points: [
            {
              id: "img-1",
              record_id: "r1",
              record_title: "2026年度体检报告",
              hospital: "协和医院",
              measured_at: "2026-04-10",
              value_num: null,
              value_text: longDesc,
              unit: null,
              ref_low: null,
              ref_high: null,
              ref_range: null,
              status: "abnormal",
              notes: null,
            },
          ],
        };
      } else if (url.startsWith("/api/members/m1/indicators")) {
        body = {
          member_id: "m1",
          total_count: 2,
          abnormal_count: 1,
          categories: ["影像检查", "血常规"],
          abnormal: [items[0]],
          groups: [
            { category: "影像检查", items: [items[0]] },
            { category: "血常规", items: [items[1]] },
          ],
        };
      } else if (url.startsWith("/api/members")) {
        body = mockMembers;
      }
      return new Response(JSON.stringify(body), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    }) as unknown as typeof fetch;

    renderPage(<IndicatorsPage />, "/indicators?only_abnormal=1");
    await waitFor(() => expect(screen.getByLabelText("仅看异常")).toBeChecked());
    expect(screen.queryByText("白细胞计数 (WBC)")).not.toBeInTheDocument();
    await waitFor(() => expect(screen.getAllByText(longDesc).length).toBeGreaterThanOrEqual(2));
  });

  it("RecordDetailPage 完整展示长文本影像指标与操作按钮", async () => {
    const longDesc = "颈椎生理曲度变直，排列尚整齐，未见明显脱位征象，椎间隙未见明显变窄";
    globalThis.fetch = vi.fn(async () => {
      return new Response(
        JSON.stringify({
          ...mockRecords[0],
          indicators: [
            {
              ...mockAbnormal[0],
              id: "img-r1",
              category: "影像检查",
              name: "颈椎 DR",
              canonical_name: "颈椎 DR",
              value_num: null,
              value_text: longDesc,
              unit: null,
              status: "abnormal",
            },
          ],
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      );
    }) as unknown as typeof fetch;

    render(
      <ThemeProvider>
        <MemoryRouter initialEntries={["/records/r1"]}>
          <Routes>
            <Route path="/records/:id" element={<RecordDetailPage />} />
          </Routes>
        </MemoryRouter>
      </ThemeProvider>,
    );

    await waitFor(() => expect(screen.getByText("颈椎 DR")).toBeInTheDocument());
    expect(screen.getByText(longDesc)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "编辑指标 颈椎 DR" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "删除指标 颈椎 DR" })).toBeInTheDocument();
  });

  it("MemberDetailPage 点击定性指标后趋势弹窗显示完整历史明细", async () => {
    const longDesc = "前列腺形态大小正常，轮廓光整，实质回声不均匀，内可见点状强回声灶";
    const qualInd = {
      ...mockAbnormal[0],
      id: "img-m1",
      category: "影像检查",
      name: "前列腺彩超",
      canonical_name: "前列腺彩超",
      value_num: null,
      value_text: longDesc,
      unit: null,
      status: "abnormal",
    };

    globalThis.fetch = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      let body: unknown = [];
      if (url.startsWith("/api/members/m1/indicators/trend")) {
        body = {
          member_id: "m1",
          canonical_name: "前列腺彩超",
          code: null,
          category: "影像检查",
          unit: null,
          points: [
            {
              id: "img-m1",
              record_id: "r1",
              record_title: "2026年度体检报告",
              hospital: "协和医院",
              measured_at: "2026-04-10",
              value_num: null,
              value_text: longDesc,
              unit: null,
              ref_low: null,
              ref_high: null,
              ref_range: null,
              status: "abnormal",
              notes: null,
            },
          ],
        };
      } else if (url.startsWith("/api/members/m1/indicators")) {
        body = {
          member_id: "m1",
          total_count: 1,
          abnormal_count: 1,
          categories: ["影像检查"],
          abnormal: [qualInd],
          groups: [{ category: "影像检查", items: [qualInd] }],
        };
      } else if (url.startsWith("/api/members/m1/records")) {
        body = mockRecords;
      } else if (
        url.startsWith("/api/members/m1/symptoms") ||
        url.startsWith("/api/members/m1/medications")
      ) {
        body = [];
      } else if (url.startsWith("/api/members/m1")) {
        body = mockMembers[0];
      }
      return new Response(JSON.stringify(body), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    }) as unknown as typeof fetch;

    render(
      <ThemeProvider>
        <MemoryRouter initialEntries={["/members/m1"]}>
          <Routes>
            <Route path="/members/:id" element={<MemberDetailPage />} />
          </Routes>
        </MemoryRouter>
      </ThemeProvider>,
    );

    await waitFor(() => expect(screen.getByText("张三 的健康档案")).toBeInTheDocument());
    const tab = screen.getByRole("tab", { name: /健康指标/ });
    fireEvent.mouseDown(tab);
    fireEvent.click(tab);

    await waitFor(() => expect(screen.getByText("前列腺彩超")).toBeInTheDocument());
    fireEvent.click(screen.getByText("前列腺彩超"));

    await waitFor(() => expect(screen.getByText("历史检测明细")).toBeInTheDocument());
    expect(screen.getByRole("dialog")).toHaveTextContent(longDesc);
  });

  it("AppShell 渲染移动端顶部栏、底部 5 Tab 导航与防溢出类", () => {
    const { container } = render(
      <ThemeProvider>
        <MemoryRouter initialEntries={["/"]}>
          <Routes>
            <Route element={<AppShell />}>
              <Route path="/" element={<div>首页内容</div>} />
            </Route>
          </Routes>
        </MemoryRouter>
      </ThemeProvider>,
    );

    expect(container.firstChild).toHaveClass("overflow-x-clip");
    expect(screen.getByRole("banner")).toBeInTheDocument();
    const bottomNav = screen.getByRole("navigation", { name: "底部导航" });
    expect(bottomNav.querySelectorAll("a")).toHaveLength(5);
  });

  it("RecordsPage 支持多选合并模式并调用 POST /api/records/merge", async () => {
    const rec2 = {
      ...mockRecords[0],
      id: "r2",
      title: "1月8日复诊病历",
      visit_date: "2026-04-17",
      type: "diagnosis",
    };
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      let body: unknown = [];
      if (url === "/api/records/merge" && init?.method === "POST") {
        body = { ...mockRecords[0], title: "合并后就诊记录", indicators: [] };
      } else if (url.startsWith("/api/records/r1")) {
        body = { ...mockRecords[0], title: "合并后就诊记录", indicators: [] };
      } else if (url.startsWith("/api/records")) {
        body = [mockRecords[0], rec2];
      } else if (url.startsWith("/api/members")) {
        body = mockMembers;
      }
      return new Response(JSON.stringify(body), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    });
    globalThis.fetch = fetchMock as unknown as typeof fetch;

    render(
      <ThemeProvider>
        <MemoryRouter initialEntries={["/records"]}>
          <Routes>
            <Route path="/records" element={<RecordsPage />} />
            <Route path="/records/:id" element={<RecordDetailPage />} />
          </Routes>
        </MemoryRouter>
      </ThemeProvider>,
    );

    await waitFor(() => expect(screen.getByText("2026年度体检报告")).toBeInTheDocument());
    fireEvent.click(screen.getByRole("button", { name: "合并记录" }));

    fireEvent.click(screen.getByRole("button", { name: /2026年度体检报告/ }));
    fireEvent.click(screen.getByRole("button", { name: /1月8日复诊病历/ }));
    fireEvent.click(screen.getByRole("button", { name: /合并所选（2 条）/ }));

    await waitFor(() => expect(screen.getByText("合并所选记录（2 条）")).toBeInTheDocument());
    fireEvent.change(screen.getByLabelText("合并后标题（可选）"), {
      target: { value: "合并后就诊记录" },
    });
    fireEvent.click(screen.getByRole("button", { name: "确认合并" }));

    await waitFor(() =>
      expect(fetchMock).toHaveBeenCalledWith(
        "/api/records/merge",
        expect.objectContaining({
          method: "POST",
          body: JSON.stringify({
            target_record_id: "r1",
            source_record_ids: ["r2"],
            title: "合并后就诊记录",
          }),
        }),
      ),
    );
    await waitFor(() =>
      expect(screen.getByText(/已成功将 2 条记录合并为一条就诊记录/)).toBeInTheDocument(),
    );
  });

  it("RecordDetailPage 合并弹窗标记疑似关联并调用 merge API", async () => {
    const related = {
      ...mockRecords[0],
      id: "r2",
      title: "协和医院复诊记录",
      visit_date: "2026-04-17",
      type: "diagnosis",
    };
    const unrelated = {
      ...mockRecords[0],
      id: "r3",
      title: "半年后外院记录",
      hospital: "华山医院",
      visit_date: "2026-10-20",
      type: "examination",
    };
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      let body: unknown = [];
      if (url === "/api/records/merge" && init?.method === "POST") {
        body = { ...mockRecords[0], indicators: mockAbnormal };
      } else if (url.startsWith("/api/records/r1")) {
        body = { ...mockRecords[0], indicators: mockAbnormal };
      } else if (url.startsWith("/api/records")) {
        body = [mockRecords[0], related, unrelated];
      }
      return new Response(JSON.stringify(body), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    });
    globalThis.fetch = fetchMock as unknown as typeof fetch;

    render(
      <ThemeProvider>
        <MemoryRouter initialEntries={["/records/r1"]}>
          <Routes>
            <Route path="/records/:id" element={<RecordDetailPage />} />
          </Routes>
        </MemoryRouter>
      </ThemeProvider>,
    );

    await waitFor(() => expect(screen.getByText("2026年度体检报告")).toBeInTheDocument());
    fireEvent.click(screen.getByRole("button", { name: "合并记录" }));

    await waitFor(() => expect(screen.getByText("协和医院复诊记录")).toBeInTheDocument());
    expect(screen.getByText("疑似关联")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /协和医院复诊记录/ }));
    fireEvent.click(screen.getByRole("button", { name: /合并到当前记录（1 条）/ }));

    await waitFor(() =>
      expect(fetchMock).toHaveBeenCalledWith(
        "/api/records/merge",
        expect.objectContaining({
          method: "POST",
          body: JSON.stringify({
            target_record_id: "r1",
            source_record_ids: ["r2"],
          }),
        }),
      ),
    );
    await waitFor(() =>
      expect(screen.getByText("已将 1 条关联记录合并到当前记录。")).toBeInTheDocument(),
    );
  });

  it("IndicatorsPage 窄屏趋势图置顶且点击列表项打开弹窗", async () => {
    const origMatchMedia = window.matchMedia;
    window.matchMedia = vi.fn().mockImplementation((query: string) => ({
      matches: query.includes("1023px"),
      media: query,
      onchange: null,
      addListener: vi.fn(),
      removeListener: vi.fn(),
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      dispatchEvent: vi.fn(),
    }));

    try {
      renderPage(<IndicatorsPage />, "/indicators");
      const panel = await waitFor(() => screen.getByTestId("indicator-trend-panel"));
      expect(panel).toHaveClass("order-first", "lg:order-none");

      const itemBtn = await waitFor(() => screen.getByRole("button", { name: /空腹血糖 \(GLU\)/ }));
      fireEvent.click(itemBtn);
      await waitFor(() => expect(screen.getByRole("dialog")).toBeInTheDocument());
      expect(screen.getByRole("dialog")).toHaveTextContent("历史检测明细");
    } finally {
      window.matchMedia = origMatchMedia;
    }
  });
});
