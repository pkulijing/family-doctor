import { Plus, Trash2 } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  INDICATOR_CATEGORIES,
  INDICATOR_STATUS_LABELS,
  type IndicatorInput,
  type IndicatorStatus,
} from "@/types";

export interface EditableIndicator extends IndicatorInput {
  _key: string;
}

export function createEmptyIndicator(): EditableIndicator {
  return {
    _key: `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
    category: undefined,
    name: "",
    value_text: "",
    unit: "",
    ref_range: "",
    status: undefined,
    notes: "",
  };
}

const DETACH_RAW_FIELDS: Partial<EditableIndicator> = {
  raw_name: undefined,
  raw_category: undefined,
  raw_value_text: undefined,
  raw_unit: undefined,
  raw_ref_range: undefined,
  source_group_id: undefined,
};

interface IndicatorEditorProps {
  items: EditableIndicator[];
  onChange: (next: EditableIndicator[]) => void;
}

export function IndicatorEditor({ items, onChange }: IndicatorEditorProps) {
  const updateItem = (key: string, patch: Partial<EditableIndicator>, detachGroup = false) => {
    const target = items.find((item) => item._key === key);
    const groupId = detachGroup ? target?.source_group_id?.trim() || "" : "";
    onChange(
      items.map((item) => {
        if (item._key === key) {
          return detachGroup ? { ...item, ...patch, ...DETACH_RAW_FIELDS } : { ...item, ...patch };
        }
        if (groupId && item.source_group_id?.trim() === groupId) {
          return { ...item, ...DETACH_RAW_FIELDS };
        }
        return item;
      }),
    );
  };

  const removeItem = (key: string) => {
    const target = items.find((item) => item._key === key);
    const groupId = target?.source_group_id?.trim() || "";
    onChange(
      items
        .filter((item) => item._key !== key)
        .map((item) =>
          groupId && item.source_group_id?.trim() === groupId
            ? { ...item, ...DETACH_RAW_FIELDS }
            : item,
        ),
    );
  };

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between">
        <span className="text-sm font-medium">结构化体检指标（{items.length} 项）</span>
        <Button
          variant="outline"
          size="sm"
          onClick={() => onChange([...items, createEmptyIndicator()])}
        >
          <Plus className="size-4" />
          添加指标
        </Button>
      </div>

      {items.length === 0 ? (
        <div className="rounded-lg border border-dashed p-4 text-center text-sm text-muted-foreground">
          暂无指标；可点击上方「AI 智能识别」自动提取，或手动添加。
        </div>
      ) : (
        <div className="space-y-3">
          {items.map((item, idx) => (
            <div key={item._key} className="rounded-lg border p-3 space-y-2.5 bg-card/60">
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs text-muted-foreground font-medium">#{idx + 1}</span>
                <Button
                  variant="ghost"
                  size="icon"
                  className="size-7 text-muted-foreground hover:text-destructive"
                  aria-label={`删除第 ${idx + 1} 项指标`}
                  onClick={() => removeItem(item._key)}
                >
                  <Trash2 className="size-3.5" />
                </Button>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                <div className="space-y-1">
                  <Label htmlFor={`ind-name-${item._key}`} className="text-xs">
                    指标名
                  </Label>
                  <Input
                    id={`ind-name-${item._key}`}
                    placeholder="如：空腹血糖"
                    value={item.name}
                    onChange={(e) =>
                      updateItem(
                        item._key,
                        {
                          name: e.target.value,
                          // 源名称变更时清理旧归并缓存与 raw_*，交由后端按当前表单值重新匹配
                          canonical_name: undefined,
                          canonical_code: undefined,
                          code: undefined,
                          category: undefined,
                          value_type: undefined,
                        },
                        true,
                      )
                    }
                  />
                </div>
                <div className="space-y-1">
                  <Label htmlFor={`ind-val-${item._key}`} className="text-xs">
                    结果
                  </Label>
                  <Input
                    id={`ind-val-${item._key}`}
                    placeholder="如：5.4 或 阴性"
                    value={item.value_text}
                    onChange={(e) =>
                      updateItem(
                        item._key,
                        {
                          value_text: e.target.value,
                          value_num: undefined,
                          status: undefined,
                        },
                        true,
                      )
                    }
                  />
                </div>
                <div className="space-y-1">
                  <Label htmlFor={`ind-unit-${item._key}`} className="text-xs">
                    单位
                  </Label>
                  <Input
                    id={`ind-unit-${item._key}`}
                    placeholder="如：mmol/L"
                    value={item.unit ?? ""}
                    onChange={(e) =>
                      updateItem(
                        item._key,
                        {
                          unit: e.target.value,
                          value_num: undefined,
                          status: undefined,
                        },
                        true,
                      )
                    }
                  />
                </div>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                <div className="space-y-1">
                  <Label htmlFor={`ind-ref-${item._key}`} className="text-xs">
                    参考范围
                  </Label>
                  <Input
                    id={`ind-ref-${item._key}`}
                    placeholder="如：3.9-6.1"
                    value={item.ref_range ?? ""}
                    onChange={(e) =>
                      updateItem(
                        item._key,
                        {
                          ref_range: e.target.value,
                          ref_low: undefined,
                          ref_high: undefined,
                          status: undefined,
                        },
                        true,
                      )
                    }
                  />
                </div>
                <div className="space-y-1">
                  <Label htmlFor={`ind-cat-${item._key}`} className="text-xs">
                    大类
                  </Label>
                  <select
                    id={`ind-cat-${item._key}`}
                    value={item.category ?? ""}
                    onChange={(e) =>
                      updateItem(item._key, {
                        category: e.target.value || undefined,
                        raw_category: undefined,
                      })
                    }
                    className="h-9 w-full rounded-md border border-input bg-background px-2.5 text-sm"
                  >
                    <option value="">自动推断</option>
                    {INDICATOR_CATEGORIES.map((c) => (
                      <option key={c} value={c}>
                        {c}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="space-y-1">
                  <Label htmlFor={`ind-status-${item._key}`} className="text-xs">
                    状态
                  </Label>
                  <select
                    id={`ind-status-${item._key}`}
                    value={item.status ?? ""}
                    onChange={(e) =>
                      updateItem(item._key, {
                        status: (e.target.value || undefined) as IndicatorStatus | undefined,
                      })
                    }
                    className="h-9 w-full rounded-md border border-input bg-background px-2.5 text-sm"
                  >
                    <option value="">自动判定</option>
                    {(Object.keys(INDICATOR_STATUS_LABELS) as IndicatorStatus[]).map((st) => (
                      <option key={st} value={st}>
                        {INDICATOR_STATUS_LABELS[st]}
                      </option>
                    ))}
                  </select>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
