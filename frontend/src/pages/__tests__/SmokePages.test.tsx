import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("pdfjs-dist/build/pdf.worker.min.mjs?url", () => ({
  default: "/mock-pdf.worker.mjs",
}));
vi.mock("pdfjs-dist", () => ({
  GlobalWorkerOptions: { workerSrc: "" },
  getDocument: vi.fn(),
}));

import { ThemeProvider } from "@/components/theme-provider";
import { HomePage } from "@/pages/HomePage";
import { IndicatorsPage } from "@/pages/IndicatorsPage";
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

  it("RecordFormPage 渲染上传区与 AI 识别按钮", async () => {
    renderPage(<RecordFormPage />, "/records/add");
    await waitFor(() => expect(screen.getByText("添加体检 / 就诊记录")).toBeInTheDocument());
    expect(screen.getByRole("button", { name: "AI 智能识别" })).toBeInTheDocument();
    expect(screen.getByLabelText("家庭成员")).toBeInTheDocument();
  });

  it("IndicatorsPage 渲染指标列表与趋势图", async () => {
    renderPage(<IndicatorsPage />, "/indicators");
    await waitFor(() => expect(screen.getByText("体检指标与历年趋势")).toBeInTheDocument());
    await waitFor(() => expect(screen.getByTestId("trend-selected-detail")).toBeInTheDocument());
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
});
