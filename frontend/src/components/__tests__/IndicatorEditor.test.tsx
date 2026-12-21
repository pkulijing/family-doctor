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

function PairedWrapper({ onLatest }: { onLatest: (items: EditableIndicator[]) => void }) {
  const [items, setItems] = useState<EditableIndicator[]>([
    {
      _key: "sbp",
      name: "收缩压",
      canonical_name: "收缩压 (SBP)",
      canonical_code: "BP_SBP",
      category: "体格检查",
      value_num: 125,
      value_text: "125",
      unit: "mmHg",
      ref_range: "90-140",
      raw_name: "血压",
      raw_category: "一般检查",
      raw_value_text: "125/73",
      raw_unit: "mmHg",
      raw_ref_range: "90-140/60-90",
      source_group_id: "grp-bp",
    },
    {
      _key: "dbp",
      name: "舒张压",
      canonical_name: "舒张压 (DBP)",
      canonical_code: "BP_DBP",
      category: "体格检查",
      value_num: 73,
      value_text: "73",
      unit: "mmHg",
      ref_range: "60-90",
      raw_name: "血压",
      raw_category: "一般检查",
      raw_value_text: "125/73",
      raw_unit: "mmHg",
      raw_ref_range: "90-140/60-90",
      source_group_id: "grp-bp",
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

  it("编辑核心字段或删除拆分项时会原子清空本行及兄弟行的 raw_* 与 source_group_id", () => {
    let latestEdit: EditableIndicator[] = [];
    const { unmount } = render(<PairedWrapper onLatest={(next) => (latestEdit = next)} />);
    const refInputs = screen.getAllByLabelText("参考范围");
    fireEvent.change(refInputs[0], { target: { value: "90-130" } });
    for (const row of latestEdit) {
      expect(row.raw_name).toBeUndefined();
      expect(row.raw_category).toBeUndefined();
      expect(row.raw_value_text).toBeUndefined();
      expect(row.raw_unit).toBeUndefined();
      expect(row.raw_ref_range).toBeUndefined();
      expect(row.source_group_id).toBeUndefined();
    }
    unmount();

    let latestDel: EditableIndicator[] = [];
    render(<PairedWrapper onLatest={(next) => (latestDel = next)} />);
    fireEvent.click(screen.getByRole("button", { name: "删除第 2 项指标" }));
    expect(latestDel).toHaveLength(1);
    expect(latestDel[0].raw_name).toBeUndefined();
    expect(latestDel[0].raw_value_text).toBeUndefined();
    expect(latestDel[0].source_group_id).toBeUndefined();
  });
});
