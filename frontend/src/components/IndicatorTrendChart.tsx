import { ExternalLink } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";

import { Badge } from "@/components/ui/badge";
import { INDICATOR_STATUS_LABELS, type IndicatorTrendPoint, statusBadgeVariant } from "@/types";

interface IndicatorTrendChartProps {
  points: IndicatorTrendPoint[];
  unit?: string | null;
}

const WIDTH = 640;
const HEIGHT = 260;
const PAD_LEFT = 50;
const PAD_RIGHT = 24;
const PAD_TOP = 24;
const PAD_BOTTOM = 40;

function pointColor(status: IndicatorTrendPoint["status"]): string {
  switch (status) {
    case "high":
      return "#f43f5e";
    case "low":
      return "#38bdf8";
    case "abnormal":
      return "#f59e0b";
    default:
      return "#10b981";
  }
}

export function IndicatorTrendChart({ points, unit }: IndicatorTrendChartProps) {
  const numericPoints = useMemo(
    () =>
      points.filter((p): p is IndicatorTrendPoint & { value_num: number } => p.value_num !== null),
    [points],
  );
  const [selectedIdx, setSelectedIdx] = useState<number>(Math.max(0, numericPoints.length - 1));

  useEffect(() => {
    setSelectedIdx(Math.max(0, numericPoints.length - 1));
  }, [numericPoints.length]);

  const latestRef = useMemo(() => {
    for (let i = numericPoints.length - 1; i >= 0; i -= 1) {
      if (numericPoints[i].ref_low !== null || numericPoints[i].ref_high !== null) {
        return { low: numericPoints[i].ref_low, high: numericPoints[i].ref_high };
      }
    }
    return { low: null, high: null };
  }, [numericPoints]);

  if (numericPoints.length === 0) {
    return (
      <div className="rounded-lg border border-dashed p-6 text-center text-sm text-muted-foreground">
        该指标暂无可用于绘制趋势曲线的数值型数据，请查看下方历史明细。
      </div>
    );
  }

  const plotW = WIDTH - PAD_LEFT - PAD_RIGHT;
  const plotH = HEIGHT - PAD_TOP - PAD_BOTTOM;

  const vals = numericPoints.map((p) => p.value_num);
  if (latestRef.low !== null) vals.push(latestRef.low);
  if (latestRef.high !== null) vals.push(latestRef.high);

  let minY = Math.min(...vals);
  let maxY = Math.max(...vals);
  if (minY === maxY) {
    minY -= Math.max(1, Math.abs(minY) * 0.2);
    maxY += Math.max(1, Math.abs(maxY) * 0.2);
  } else {
    const pad = (maxY - minY) * 0.15;
    minY -= pad;
    maxY += pad;
  }

  const toX = (idx: number) =>
    numericPoints.length === 1
      ? PAD_LEFT + plotW / 2
      : PAD_LEFT + (idx / (numericPoints.length - 1)) * plotW;
  const toY = (val: number) => PAD_TOP + ((maxY - val) / (maxY - minY)) * plotH;

  const linePath = numericPoints
    .map(
      (p, idx) => `${idx === 0 ? "M" : "L"} ${toX(idx).toFixed(1)} ${toY(p.value_num).toFixed(1)}`,
    )
    .join(" ");

  const yTicks = [0, 0.25, 0.5, 0.75, 1].map((t) => minY + (maxY - minY) * t);
  const safeSelectedIdx = Math.min(selectedIdx, numericPoints.length - 1);
  const selected = numericPoints[safeSelectedIdx];

  const hasBand = latestRef.low !== null || latestRef.high !== null;
  const bandTop = latestRef.high !== null ? toY(latestRef.high) : PAD_TOP;
  const bandBottom = latestRef.low !== null ? toY(latestRef.low) : PAD_TOP + plotH;
  const clampedTop = Math.max(PAD_TOP, bandTop);
  const clampedBottom = Math.min(PAD_TOP + plotH, bandBottom);

  return (
    <div className="space-y-3">
      <div className="rounded-lg border bg-card p-3 overflow-x-auto">
        <svg
          viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
          className="w-full min-w-[320px] h-auto"
          role="img"
          aria-label="指标历年变化趋势图"
        >
          {/* 正常参考区间阴影带 */}
          {hasBand && clampedBottom > clampedTop && (
            <rect
              data-testid="reference-band"
              x={PAD_LEFT}
              y={clampedTop}
              width={plotW}
              height={clampedBottom - clampedTop}
              fill="rgb(16 185 129 / 0.14)"
            />
          )}

          {/* 水平网格与刻度 */}
          {yTicks.map((tick) => {
            const y = toY(tick);
            return (
              <g key={tick}>
                <line
                  x1={PAD_LEFT}
                  y1={y}
                  x2={PAD_LEFT + plotW}
                  y2={y}
                  stroke="currentColor"
                  strokeOpacity={0.12}
                  strokeDasharray="3 3"
                />
                <text
                  x={PAD_LEFT - 8}
                  y={y + 4}
                  textAnchor="end"
                  fontSize="11"
                  fill="currentColor"
                  opacity={0.6}
                >
                  {tick >= 100 ? tick.toFixed(0) : tick.toFixed(1)}
                </text>
              </g>
            );
          })}

          {/* 上下限虚线 */}
          {latestRef.high !== null && (
            <line
              x1={PAD_LEFT}
              y1={toY(latestRef.high)}
              x2={PAD_LEFT + plotW}
              y2={toY(latestRef.high)}
              stroke="#10b981"
              strokeOpacity={0.55}
              strokeDasharray="4 4"
            />
          )}
          {latestRef.low !== null && (
            <line
              x1={PAD_LEFT}
              y1={toY(latestRef.low)}
              x2={PAD_LEFT + plotW}
              y2={toY(latestRef.low)}
              stroke="#10b981"
              strokeOpacity={0.55}
              strokeDasharray="4 4"
            />
          )}

          {/* 折线 */}
          {numericPoints.length > 1 && (
            <path
              d={linePath}
              fill="none"
              stroke="currentColor"
              strokeOpacity={0.7}
              strokeWidth={2}
            />
          )}

          {/* 数据点与日期标签 */}
          {numericPoints.map((p, idx) => {
            const cx = toX(idx);
            const cy = toY(p.value_num);
            const isSelected = idx === safeSelectedIdx;
            return (
              <g key={p.id}>
                <text
                  x={cx}
                  y={HEIGHT - 12}
                  textAnchor="middle"
                  fontSize="10"
                  fill="currentColor"
                  opacity={0.65}
                >
                  {p.measured_at.slice(0, 10)}
                </text>
                {/* biome-ignore lint/a11y/useSemanticElements: SVG circle 无法直接替换为 HTML button，已补齐 tabIndex/aria-label/Enter/Space 键盘交互 */}
                <circle
                  data-testid={`trend-point-${idx}`}
                  role="button"
                  tabIndex={0}
                  aria-label={`${p.measured_at} ${p.value_text} ${p.unit ?? unit ?? ""}`}
                  cx={cx}
                  cy={cy}
                  r={isSelected ? 7 : 5}
                  fill={pointColor(p.status)}
                  stroke="var(--background)"
                  strokeWidth={2}
                  className="cursor-pointer transition-all focus:outline-none"
                  onMouseEnter={() => setSelectedIdx(idx)}
                  onClick={() => setSelectedIdx(idx)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" || e.key === " ") {
                      e.preventDefault();
                      setSelectedIdx(idx);
                    }
                  }}
                />
              </g>
            );
          })}
        </svg>
      </div>

      {selected && (
        <div
          className="rounded-lg border bg-muted/30 p-3 flex flex-wrap items-center justify-between gap-2 text-sm"
          data-testid="trend-selected-detail"
        >
          <div className="space-y-1">
            <div className="flex items-center gap-2 flex-wrap">
              <span className="font-semibold">
                {selected.value_text} {selected.unit ?? unit ?? ""}
              </span>
              <Badge variant={statusBadgeVariant(selected.status)}>
                {INDICATOR_STATUS_LABELS[selected.status]}
              </Badge>
              {selected.ref_range && (
                <span className="text-xs text-muted-foreground">参考：{selected.ref_range}</span>
              )}
            </div>
            <div className="text-xs text-muted-foreground">
              {selected.measured_at}
              {selected.hospital ? ` · ${selected.hospital}` : ""}
              {selected.record_title ? ` · ${selected.record_title}` : ""}
            </div>
          </div>
          <Link
            to={`/records/${selected.record_id}`}
            className="inline-flex items-center gap-1 text-xs font-medium text-primary hover:underline"
          >
            查看原报告
            <ExternalLink className="size-3.5" />
          </Link>
        </div>
      )}
    </div>
  );
}
