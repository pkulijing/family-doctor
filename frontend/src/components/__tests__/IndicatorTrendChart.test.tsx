import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";

import { IndicatorTrendChart } from "@/components/IndicatorTrendChart";
import type { IndicatorTrendPoint } from "@/types";

const SAMPLE_POINTS: IndicatorTrendPoint[] = [
  {
    id: "p1",
    record_id: "r1",
    record_title: "2025体检报告",
    hospital: "人民医院",
    measured_at: "2025-05-01",
    value_num: 5.4,
    value_text: "5.4",
    unit: "mmol/L",
    ref_low: 3.9,
    ref_high: 6.1,
    ref_range: "3.9-6.1",
    status: "normal",
    notes: null,
  },
  {
    id: "p2",
    record_id: "r2",
    record_title: "2026体检报告",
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
];

describe("IndicatorTrendChart", () => {
  it("渲染参考区间阴影带与全部数据点，点击可切换选中明细与原报告链接", () => {
    render(
      <MemoryRouter>
        <IndicatorTrendChart points={SAMPLE_POINTS} unit="mmol/L" />
      </MemoryRouter>,
    );

    expect(screen.getByTestId("reference-band")).toBeInTheDocument();
    expect(screen.getByTestId("trend-selected-detail")).toHaveTextContent("6.8 mmol/L");
    expect(screen.getByRole("link", { name: "查看原报告" })).toHaveAttribute("href", "/records/r2");

    fireEvent.click(screen.getByTestId("trend-point-0"));
    expect(screen.getByTestId("trend-selected-detail")).toHaveTextContent("5.4 mmol/L");
    expect(screen.getByRole("link", { name: "查看原报告" })).toHaveAttribute("href", "/records/r1");
  });

  it("无数值型数据时展示状态轨道图", () => {
    render(
      <MemoryRouter>
        <IndicatorTrendChart
          valueType="semi_quant"
          points={[
            {
              ...SAMPLE_POINTS[0],
              value_num: null,
              value_text: "阴性",
              status: "normal",
            },
            {
              ...SAMPLE_POINTS[1],
              value_num: null,
              value_text: "++",
              status: "abnormal",
            },
          ]}
        />
      </MemoryRouter>,
    );

    expect(screen.getByTestId("semi-quant-track")).toBeInTheDocument();
    expect(screen.getByText(/正常 1 次/)).toBeInTheDocument();
    expect(screen.getByText(/异常 1 次/)).toBeInTheDocument();
  });

  it("支持关联指标同图合并对比并可切换回单线", () => {
    render(
      <MemoryRouter>
        <IndicatorTrendChart
          points={SAMPLE_POINTS}
          unit="mmHg"
          pairGroupTitle="血压（收缩压 / 舒张压）"
          pairedSeries={[
            {
              canonical_name: "收缩压 (SBP)",
              canonical_code: "BP_SBP",
              short_label: "收缩压",
              unit: "mmHg",
              points: [
                { ...SAMPLE_POINTS[0], value_num: 120, value_text: "120", unit: "mmHg" },
                { ...SAMPLE_POINTS[1], value_num: 135, value_text: "135", unit: "mmHg" },
              ],
            },
            {
              canonical_name: "舒张压 (DBP)",
              canonical_code: "BP_DBP",
              short_label: "舒张压",
              unit: "mmHg",
              points: [
                { ...SAMPLE_POINTS[0], id: "d1", value_num: 78, value_text: "78", unit: "mmHg" },
                { ...SAMPLE_POINTS[1], id: "d2", value_num: 86, value_text: "86", unit: "mmHg" },
              ],
            },
          ]}
        />
      </MemoryRouter>,
    );

    expect(screen.getByTestId("paired-trend-chart")).toBeInTheDocument();
    expect(screen.getByTestId("paired-selected-detail")).toHaveTextContent("135 mmHg");
    expect(screen.getByTestId("paired-selected-detail")).toHaveTextContent("86 mmHg");

    fireEvent.click(screen.getByRole("button", { name: "仅看当前项" }));
    expect(screen.queryByTestId("paired-trend-chart")).not.toBeInTheDocument();
    expect(screen.getByTestId("trend-selected-detail")).toBeInTheDocument();
  });

  it("长文本影像结论支持锚点徽章与双期并排对比", () => {
    render(
      <MemoryRouter>
        <IndicatorTrendChart
          valueType="text"
          points={[
            {
              ...SAMPLE_POINTS[0],
              value_num: null,
              value_text: "左叶甲状腺囊性结节 0.2×0.15cm",
              status: "abnormal",
              raw_name: "甲状腺彩超",
            },
            {
              ...SAMPLE_POINTS[1],
              value_num: null,
              value_text: "双叶甲状腺未见明显异常，C-TIRADS 1类",
              status: "normal",
              raw_name: "甲状腺超声",
            },
          ]}
        />
      </MemoryRouter>,
    );

    expect(screen.getByTestId("text-timeline-view")).toBeInTheDocument();
    expect(screen.getByText("0.2×0.15cm")).toBeInTheDocument();
    expect(screen.getByText("C-TIRADS 1类")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "双期对比" }));
    expect(screen.getByTestId("text-compare-grid")).toBeInTheDocument();
  });

  it("混合体检与门诊来源点展示图例与来源徽章", () => {
    render(
      <MemoryRouter>
        <IndicatorTrendChart
          points={[
            { ...SAMPLE_POINTS[0], record_type: "report", value_num: 1.0, value_text: "1.0" },
            { ...SAMPLE_POINTS[1], record_type: "diagnosis", value_num: 0.8, value_text: "0.8" },
          ]}
        />
      </MemoryRouter>,
    );

    expect(screen.getByText("实心点：体检 · 虚线环：门诊复查")).toBeInTheDocument();
    expect(screen.getByTestId("trend-selected-detail")).toHaveTextContent("门诊");
    fireEvent.click(screen.getByTestId("trend-point-0"));
    expect(screen.getByTestId("trend-selected-detail")).toHaveTextContent("体检");
  });
});
