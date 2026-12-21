import { fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";
import { describe, expect, it } from "vitest";

import { type EditableIndicator, IndicatorEditor } from "@/components/IndicatorEditor";

function Wrapper({ onLatest }: { onLatest: (items: EditableIndicator[]) => void }) {
  const [items, setItems] = useState<EditableIndicator[]>([
    {
      _key: "i1",
      name: "空腹血糖",
      canonical_name: "空腹血糖 (GLU)",
      code: "GLU",
      category: "血糖",
      value_num: 5.4,
      value_text: "5.4",
      unit: "mmol/L",
      ref_low: 3.9,
      ref_high: 6.1,
      ref_range: "3.9-6.1",
      status: "normal",
    },
  ]);
  return (
    <IndicatorEditor
      items={items}
      onChange={(next) => {
        setItems(next);
        onLatest(next);
      }}
    />
  );
}

describe("IndicatorEditor", () => {
  it("修改指标名、结果值或参考范围时会清空旧派生缓存字段", () => {
    let latest: EditableIndicator[] = [];
    render(<Wrapper onLatest={(next) => (latest = next)} />);

    fireEvent.change(screen.getByLabelText("指标名"), { target: { value: "甘油三酯" } });
    expect(latest[0].canonical_name).toBeUndefined();
    expect(latest[0].code).toBeUndefined();
    expect(latest[0].category).toBeUndefined();

    fireEvent.change(screen.getByLabelText("结果"), { target: { value: "8.5" } });
    expect(latest[0].value_num).toBeUndefined();
    expect(latest[0].status).toBeUndefined();

    fireEvent.change(screen.getByLabelText("参考范围"), { target: { value: "3.0-5.0" } });
    expect(latest[0].ref_low).toBeUndefined();
    expect(latest[0].ref_high).toBeUndefined();
    expect(latest[0].status).toBeUndefined();
  });
});
