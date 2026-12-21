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

  it("无数值型数据时展示友好提示", () => {
    render(
      <MemoryRouter>
        <IndicatorTrendChart
          points={[
            {
              ...SAMPLE_POINTS[0],
              value_num: null,
              value_text: "阴性",
            },
          ]}
        />
      </MemoryRouter>,
    );

    expect(screen.getByText(/暂无可用于绘制趋势曲线/)).toBeInTheDocument();
  });
});
