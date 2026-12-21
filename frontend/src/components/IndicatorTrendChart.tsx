import { AlertTriangle, Columns2, ExternalLink, ListTree } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  extractClinicalHighlights,
  formatConversionHint,
  INDICATOR_STATUS_LABELS,
  type IndicatorPairedSeries,
  type IndicatorTrendPoint,
  type IndicatorValueType,
  indicatorSourceLabel,
  isAbnormalStatus,
  statusBadgeVariant,
} from "@/types";

interface IndicatorTrendChartProps {
  points: IndicatorTrendPoint[];
  unit?: string | null;
  valueType?: IndicatorValueType;
  pairGroupTitle?: string | null;
  pairedSeries?: IndicatorPairedSeries[];
}

const WIDTH = 640;
const HEIGHT = 260;
const PAD_LEFT = 50;
const PAD_RIGHT = 24;
const PAD_TOP = 24;
const PAD_BOTTOM = 40;

const SERIES_COLORS = ["#0ea5e9", "#f97316", "#10b981", "#a855f7"];

function pointColor(status: IndicatorTrendPoint["status"]): string {
  switch (status) {
    case "high":
      return "#f43f5e";
    case "low":
      return "#38bdf8";
    case "abnormal":
      return "#f59e0b";
    case "not_done":
      return "#94a3b8";
    default:
      return "#10b981";
  }
}

function semiQuantSeverityColor(point: IndicatorTrendPoint): {
  bg: string;
  ring: string;
  text: string;
} {
  if (point.status === "not_done") {
    return {
      bg: "bg-transparent border-dashed border-muted-foreground/60",
      ring: "ring-muted-foreground/40",
      text: "text-muted-foreground",
    };
  }
  const val = point.value_text.trim().toLowerCase();
  const plusCount = (val.match(/\+/g) || []).length;
  if (plusCount >= 2 || val.includes("2+") || val.includes("3+") || val.includes("4+")) {
    return { bg: "bg-rose-500 border-rose-500", ring: "ring-rose-400/50", text: "text-rose-500" };
  }
  if (plusCount === 1 || val.includes("阳性") || val.includes("1+")) {
    if (val.includes("弱") || val.includes("±") || val.includes("+-") || val.includes("微量")) {
      return {
        bg: "bg-amber-400 border-amber-400",
        ring: "ring-amber-300/50",
        text: "text-amber-500",
      };
    }
    return {
      bg: "bg-orange-500 border-orange-500",
      ring: "ring-orange-400/50",
      text: "text-orange-500",
    };
  }
  if (point.status !== "normal") {
    return {
      bg: "bg-amber-500 border-amber-500",
      ring: "ring-amber-400/50",
      text: "text-amber-500",
    };
  }
  return {
    bg: "bg-emerald-500 border-emerald-500",
    ring: "ring-emerald-400/50",
    text: "text-emerald-600 dark:text-emerald-400",
  };
}

function PairedMultiSeriesChart({
  title,
  seriesList,
  fallbackUnit,
}: {
  title: string;
  seriesList: IndicatorPairedSeries[];
  fallbackUnit?: string | null;
}) {
  const normalizedSeries = useMemo(
    () =>
      seriesList.map((s) => ({
        ...s,
        numericPoints: s.points.filter(
          (p): p is IndicatorTrendPoint & { value_num: number } =>
            p.status !== "not_done" && p.value_num !== null,
        ),
      })),
    [seriesList],
  );

  const dates = useMemo(() => {
    const set = new Set<string>();
    for (const s of normalizedSeries) {
      for (const p of s.numericPoints) {
        set.add(p.measured_at.slice(0, 10));
      }
    }
    return [...set].sort();
  }, [normalizedSeries]);

  const hasMixedSource = useMemo(() => {
    let hasReport = false;
    let hasVisit = false;
    for (const s of normalizedSeries) {
      for (const p of s.numericPoints) {
        if (!p.record_type) continue;
        if (p.record_type === "report") hasReport = true;
        else hasVisit = true;
      }
    }
    return hasReport && hasVisit;
  }, [normalizedSeries]);

  const [selectedDateIdx, setSelectedDateIdx] = useState<number>(Math.max(0, dates.length - 1));

  useEffect(() => {
    setSelectedDateIdx(Math.max(0, dates.length - 1));
  }, [dates.length]);

  if (dates.length === 0) {
    return (
      <div className="rounded-lg border border-dashed p-6 text-center text-sm text-muted-foreground">
        该关联指标组暂无可用于绘图的数值型数据。
      </div>
    );
  }

  const allVals: number[] = [];
  for (const s of normalizedSeries) {
    for (const p of s.numericPoints) allVals.push(p.value_num);
  }
  let minY = Math.min(...allVals);
  let maxY = Math.max(...allVals);
  if (minY === maxY) {
    minY -= Math.max(0.5, Math.abs(minY) * 0.2);
    maxY += Math.max(0.5, Math.abs(maxY) * 0.2);
  } else {
    const pad = (maxY - minY) * 0.15;
    minY -= pad;
    maxY += pad;
  }

  const plotW = WIDTH - PAD_LEFT - PAD_RIGHT;
  const plotH = HEIGHT - PAD_TOP - PAD_BOTTOM;
  const dateIndexMap = new Map(dates.map((d, i) => [d, i]));
  const toX = (dateKey: string) => {
    const idx = dateIndexMap.get(dateKey) ?? 0;
    return dates.length === 1
      ? PAD_LEFT + plotW / 2
      : PAD_LEFT + (idx / (dates.length - 1)) * plotW;
  };
  const toY = (val: number) => PAD_TOP + ((maxY - val) / (maxY - minY)) * plotH;
  const yTicks = [0, 0.25, 0.5, 0.75, 1].map((t) => minY + (maxY - minY) * t);

  const safeIdx = Math.min(selectedDateIdx, dates.length - 1);
  const selectedDate = dates[safeIdx];

  return (
    <div className="space-y-3" data-testid="paired-trend-chart">
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
        <span className="font-medium text-muted-foreground">{title}</span>
        <div className="flex flex-wrap items-center gap-3">
          {normalizedSeries.map((s, si) => {
            const latest = s.numericPoints[s.numericPoints.length - 1];
            const color = SERIES_COLORS[si % SERIES_COLORS.length];
            return (
              <span key={s.canonical_name} className="inline-flex items-center gap-1.5">
                <span
                  className="inline-block size-2.5 rounded-full"
                  style={{ backgroundColor: color }}
                />
                <span className="font-medium">{s.short_label}</span>
                {latest && (
                  <span className="text-muted-foreground">
                    {latest.value_text} {latest.unit ?? s.unit ?? fallbackUnit ?? ""}
                  </span>
                )}
              </span>
            );
          })}
        </div>
      </div>

      <div className="rounded-lg border bg-card p-3 overflow-x-auto">
        <svg
          viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
          className="w-full min-w-[320px] h-auto"
          role="img"
          aria-label={`${title} 合并对比趋势图`}
        >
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

          {/* 选中日期垂直参考线 */}
          <line
            x1={toX(selectedDate)}
            y1={PAD_TOP}
            x2={toX(selectedDate)}
            y2={PAD_TOP + plotH}
            stroke="currentColor"
            strokeOpacity={0.2}
            strokeDasharray="4 4"
          />

          {/* 多条序列折线 */}
          {normalizedSeries.map((s, si) => {
            if (s.numericPoints.length < 2) return null;
            const color = SERIES_COLORS[si % SERIES_COLORS.length];
            const byDate = new Map<string, IndicatorTrendPoint & { value_num: number }>();
            for (const p of s.numericPoints) {
              byDate.set(p.measured_at.slice(0, 10), p);
            }
            const ordered = dates
              .map((d) => byDate.get(d))
              .filter((p): p is IndicatorTrendPoint & { value_num: number } => Boolean(p));
            const path = ordered
              .map(
                (p, idx) =>
                  `${idx === 0 ? "M" : "L"} ${toX(p.measured_at.slice(0, 10)).toFixed(1)} ${toY(p.value_num).toFixed(1)}`,
              )
              .join(" ");
            return (
              <path
                key={s.canonical_name}
                d={path}
                fill="none"
                stroke={color}
                strokeWidth={2.2}
                strokeOpacity={0.9}
              />
            );
          })}

          {/* X 轴日期标签 */}
          {dates.map((d, idx) => (
            <text
              key={d}
              x={toX(d)}
              y={HEIGHT - 12}
              textAnchor="middle"
              fontSize="10"
              fill="currentColor"
              opacity={idx === safeIdx ? 0.95 : 0.6}
              fontWeight={idx === safeIdx ? 600 : 400}
            >
              {d}
            </text>
          ))}

          {/* 数据点 */}
          {normalizedSeries.map((s, si) => {
            const color = SERIES_COLORS[si % SERIES_COLORS.length];
            return s.numericPoints.map((p) => {
              const dateKey = p.measured_at.slice(0, 10);
              const dIdx = dateIndexMap.get(dateKey) ?? 0;
              const isSelected = dIdx === safeIdx;
              const isVisitPt = Boolean(
                hasMixedSource && p.record_type && p.record_type !== "report",
              );
              return (
                <g key={`${s.canonical_name}-${p.id}`}>
                  {isVisitPt && (
                    <circle
                      cx={toX(dateKey)}
                      cy={toY(p.value_num)}
                      r={isSelected ? 9.5 : 7.5}
                      fill="none"
                      stroke={color}
                      strokeWidth={1.5}
                      strokeDasharray="2 2"
                      pointerEvents="none"
                    />
                  )}
                  {/* biome-ignore lint/a11y/useSemanticElements: SVG circle 无法直接替换为 HTML button，已补齐 tabIndex/aria-label/Enter/Space 键盘交互 */}
                  <circle
                    data-testid={`paired-point-${si}-${dIdx}`}
                    role="button"
                    tabIndex={0}
                    aria-label={`${dateKey} ${s.short_label} ${p.value_text} ${p.unit ?? s.unit ?? ""}`}
                    cx={toX(dateKey)}
                    cy={toY(p.value_num)}
                    r={isSelected ? 6.5 : 4.5}
                    fill={isAbnormalStatus(p.status) ? pointColor(p.status) : color}
                    stroke="var(--background)"
                    strokeWidth={2}
                    className="cursor-pointer transition-all focus:outline-none"
                    onMouseEnter={() => setSelectedDateIdx(dIdx)}
                    onClick={() => setSelectedDateIdx(dIdx)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" || e.key === " ") {
                        e.preventDefault();
                        setSelectedDateIdx(dIdx);
                      }
                    }}
                  />
                </g>
              );
            });
          })}
        </svg>
        {hasMixedSource && (
          <div className="mt-1.5 text-[11px] text-muted-foreground text-right">
            实心点：体检 · 虚线环：门诊复查
          </div>
        )}
      </div>

      {/* 选中日期同屏详情 */}
      <div
        className="rounded-lg border bg-muted/30 p-3 space-y-2 text-sm"
        data-testid="paired-selected-detail"
      >
        <div className="text-xs font-medium text-muted-foreground">{selectedDate} 同步对照</div>
        <div className="divide-y divide-border/60">
          {normalizedSeries.map((s, si) => {
            const matched = s.numericPoints.filter(
              (p) => p.measured_at.slice(0, 10) === selectedDate,
            );
            const pt = matched[matched.length - 1];
            const color = SERIES_COLORS[si % SERIES_COLORS.length];
            const convHint = pt ? formatConversionHint(pt) : null;
            const srcLabel = pt ? indicatorSourceLabel(pt.record_type) : null;
            return (
              <div
                key={s.canonical_name}
                className="py-1.5 flex flex-wrap items-center justify-between gap-2"
              >
                <div className="flex items-center gap-2 flex-wrap min-w-0">
                  <span
                    className="inline-block size-2.5 rounded-full shrink-0"
                    style={{ backgroundColor: color }}
                  />
                  <span className="font-medium">{s.short_label}</span>
                  {pt ? (
                    <>
                      <span className="font-semibold">
                        {pt.value_text} {pt.unit ?? s.unit ?? fallbackUnit ?? ""}
                      </span>
                      <Badge variant={statusBadgeVariant(pt.status)}>
                        {INDICATOR_STATUS_LABELS[pt.status]}
                      </Badge>
                      {srcLabel && (
                        <Badge variant="outline" className="text-[11px]">
                          {srcLabel}
                        </Badge>
                      )}
                      {convHint && (
                        <span className="text-xs text-muted-foreground">({convHint})</span>
                      )}
                      {pt.ref_range && (
                        <span className="text-xs text-muted-foreground">参考：{pt.ref_range}</span>
                      )}
                    </>
                  ) : (
                    <span className="text-xs text-muted-foreground">当日无记录</span>
                  )}
                </div>
                {pt && (
                  <Link
                    to={`/records/${pt.record_id}`}
                    className="inline-flex items-center gap-1 text-xs font-medium text-primary hover:underline shrink-0"
                  >
                    查看原报告
                    <ExternalLink className="size-3.5" />
                  </Link>
                )}
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}

function SemiQuantTrackView({ points }: { points: IndicatorTrendPoint[] }) {
  const [selectedIdx, setSelectedIdx] = useState(Math.max(0, points.length - 1));
  useEffect(() => {
    setSelectedIdx(Math.max(0, points.length - 1));
  }, [points.length]);

  const normalCount = points.filter((p) => p.status === "normal").length;
  const abnormalCount = points.filter((p) => isAbnormalStatus(p.status)).length;
  const safeIdx = Math.min(selectedIdx, Math.max(0, points.length - 1));
  const selected = points[safeIdx];

  return (
    <div className="space-y-3" data-testid="semi-quant-track">
      <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
        <span>共 {points.length} 次记录</span>
        <span>·</span>
        <span className="text-emerald-600 dark:text-emerald-400">正常 {normalCount} 次</span>
        {abnormalCount > 0 && (
          <>
            <span>·</span>
            <span className="text-amber-600 dark:text-amber-400">异常 {abnormalCount} 次</span>
          </>
        )}
      </div>

      <div className="rounded-lg border bg-card p-4 overflow-x-auto">
        <div className="relative flex items-start justify-between gap-3 min-w-max">
          <div className="absolute left-4 right-4 top-3 h-0.5 bg-border" />
          {points.map((p, idx) => {
            const style = semiQuantSeverityColor(p);
            const active = idx === safeIdx;
            return (
              <button
                key={p.id}
                type="button"
                onClick={() => setSelectedIdx(idx)}
                data-testid={`semi-quant-node-${idx}`}
                className="relative z-10 flex flex-col items-center gap-1.5 px-2 cursor-pointer group focus:outline-none"
              >
                <span
                  className={`size-6 rounded-full border-2 transition-transform ${style.bg} ${
                    active ? `scale-110 ring-4 ${style.ring}` : "group-hover:scale-105"
                  }`}
                />
                <span className="text-[11px] font-medium text-muted-foreground">
                  {p.measured_at.slice(0, 10)}
                </span>
                <span className={`text-xs font-semibold max-w-[90px] truncate ${style.text}`}>
                  {p.value_text}
                </span>
              </button>
            );
          })}
        </div>
      </div>

      {selected && (
        <div className="rounded-lg border bg-muted/30 p-3 flex flex-wrap items-center justify-between gap-2 text-sm">
          <div className="space-y-1">
            <div className="flex items-center gap-2 flex-wrap">
              <span className="font-semibold">{selected.value_text}</span>
              <Badge variant={statusBadgeVariant(selected.status)}>
                {INDICATOR_STATUS_LABELS[selected.status]}
              </Badge>
              {indicatorSourceLabel(selected.record_type) && (
                <Badge variant="outline" className="text-[11px]">
                  {indicatorSourceLabel(selected.record_type)}
                </Badge>
              )}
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

function TextTimelineView({ points }: { points: IndicatorTrendPoint[] }) {
  const orderedDesc = useMemo(() => points.slice().reverse(), [points]);
  const [viewMode, setViewMode] = useState<"timeline" | "compare">("timeline");
  const [activeId, setActiveId] = useState<string>(orderedDesc[0]?.id ?? "");
  const [leftId, setLeftId] = useState<string>(orderedDesc[0]?.id ?? "");
  const [rightId, setRightId] = useState<string>(orderedDesc[1]?.id ?? orderedDesc[0]?.id ?? "");

  useEffect(() => {
    setActiveId(orderedDesc[0]?.id ?? "");
    setLeftId(orderedDesc[0]?.id ?? "");
    setRightId(orderedDesc[1]?.id ?? orderedDesc[0]?.id ?? "");
  }, [orderedDesc]);

  const leftPoint = orderedDesc.find((p) => p.id === leftId) ?? orderedDesc[0];
  const rightPoint = orderedDesc.find((p) => p.id === rightId) ?? orderedDesc[1] ?? orderedDesc[0];

  const renderFindingCard = (p: IndicatorTrendPoint, highlighted = false) => {
    const anchors = extractClinicalHighlights(p.value_text);
    const rawNameDiff = p.raw_name && p.name && p.raw_name !== p.name ? p.raw_name : p.raw_name;
    const srcLabel = indicatorSourceLabel(p.record_type);
    return (
      <div
        className={`rounded-lg border p-3.5 space-y-2 transition-colors ${
          highlighted ? "border-primary bg-primary/5" : "bg-card"
        }`}
      >
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div className="min-w-0">
            <div className="text-sm font-semibold">
              {p.measured_at.slice(0, 10)}
              {p.hospital ? ` · ${p.hospital}` : ""}
            </div>
            <div className="text-xs text-muted-foreground flex flex-wrap items-center gap-1.5">
              <Link to={`/records/${p.record_id}`} className="text-primary hover:underline">
                {p.record_title ?? "查看原报告"}
              </Link>
              {rawNameDiff && <span>· 原项：{rawNameDiff}</span>}
            </div>
          </div>
          <div className="flex items-center gap-1.5 shrink-0">
            {srcLabel && (
              <Badge variant="outline" className="text-[11px]">
                {srcLabel}
              </Badge>
            )}
            <Badge variant={statusBadgeVariant(p.status)} className="shrink-0">
              {INDICATOR_STATUS_LABELS[p.status]}
            </Badge>
          </div>
        </div>

        {anchors.length > 0 && (
          <div className="flex flex-wrap gap-1.5">
            {anchors.map((tag) => (
              <Badge key={tag} variant="outline" className="text-[11px] bg-background">
                {tag}
              </Badge>
            ))}
          </div>
        )}

        <p className="text-sm leading-relaxed whitespace-pre-wrap break-words text-foreground/95">
          {p.value_text}
        </p>
      </div>
    );
  };

  return (
    <div className="space-y-3" data-testid="text-timeline-view">
      {/* 历年状态脉冲条 + 模式切换 */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-1.5">
          {points.map((p) => {
            const selected = viewMode === "timeline" && p.id === activeId;
            return (
              <button
                key={p.id}
                type="button"
                onClick={() => {
                  setViewMode("timeline");
                  setActiveId(p.id);
                }}
                className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-xs font-medium cursor-pointer transition-colors ${
                  selected ? "border-primary bg-primary/10" : "hover:bg-accent"
                }`}
              >
                <span
                  className="inline-block size-2 rounded-full"
                  style={{ backgroundColor: pointColor(p.status) }}
                />
                <span>{p.measured_at.slice(0, 7)}</span>
                <span className="text-muted-foreground">{INDICATOR_STATUS_LABELS[p.status]}</span>
              </button>
            );
          })}
        </div>

        {orderedDesc.length >= 2 && (
          <div className="inline-flex rounded-md border p-0.5 bg-muted/40">
            <Button
              type="button"
              variant={viewMode === "timeline" ? "secondary" : "ghost"}
              size="sm"
              className="h-7 px-2.5 text-xs"
              onClick={() => setViewMode("timeline")}
            >
              <ListTree className="size-3.5" />
              时间轴
            </Button>
            <Button
              type="button"
              variant={viewMode === "compare" ? "secondary" : "ghost"}
              size="sm"
              className="h-7 px-2.5 text-xs"
              onClick={() => setViewMode("compare")}
            >
              <Columns2 className="size-3.5" />
              双期对比
            </Button>
          </div>
        )}
      </div>

      {viewMode === "compare" && leftPoint && rightPoint ? (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3" data-testid="text-compare-grid">
          <div className="space-y-2">
            <select
              aria-label="选择左侧对比期次"
              value={leftPoint.id}
              onChange={(e) => setLeftId(e.target.value)}
              className="h-8 w-full rounded-md border border-input bg-background px-2 text-xs"
            >
              {orderedDesc.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.measured_at.slice(0, 10)} · {p.hospital ?? p.record_title ?? "报告"}
                </option>
              ))}
            </select>
            {renderFindingCard(leftPoint)}
          </div>
          <div className="space-y-2">
            <select
              aria-label="选择右侧对比期次"
              value={rightPoint.id}
              onChange={(e) => setRightId(e.target.value)}
              className="h-8 w-full rounded-md border border-input bg-background px-2 text-xs"
            >
              {orderedDesc.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.measured_at.slice(0, 10)} · {p.hospital ?? p.record_title ?? "报告"}
                </option>
              ))}
            </select>
            {renderFindingCard(rightPoint)}
          </div>
        </div>
      ) : (
        <div className="relative pl-5 space-y-3 before:absolute before:left-[7px] before:top-2 before:bottom-2 before:w-px before:bg-border">
          {orderedDesc.map((p) => (
            <div key={p.id} className="relative">
              <span
                className="absolute -left-5 top-4 size-3.5 rounded-full border-2 border-background"
                style={{ backgroundColor: pointColor(p.status) }}
              />
              {renderFindingCard(p, p.id === activeId)}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

export function IndicatorTrendChart({
  points,
  unit,
  valueType = "numeric",
  pairGroupTitle,
  pairedSeries,
}: IndicatorTrendChartProps) {
  const hasPaired = Boolean(pairedSeries && pairedSeries.length >= 2);
  const [pairedMode, setPairedMode] = useState<boolean>(hasPaired);

  useEffect(() => {
    setPairedMode(Boolean(pairedSeries && pairedSeries.length >= 2));
  }, [pairedSeries]);

  const numericPoints = useMemo(
    () =>
      points.filter(
        (p): p is IndicatorTrendPoint & { value_num: number } =>
          p.status !== "not_done" && p.value_num !== null,
      ),
    [points],
  );
  const [selectedIdx, setSelectedIdx] = useState<number>(Math.max(0, numericPoints.length - 1));

  useEffect(() => {
    setSelectedIdx(Math.max(0, numericPoints.length - 1));
  }, [numericPoints.length]);

  const distinctUnits = useMemo(() => {
    const set = new Set<string>();
    for (const p of numericPoints) {
      const u = (p.unit ?? "").trim();
      if (u) set.add(u);
    }
    return [...set];
  }, [numericPoints]);

  const hasMixedSource = useMemo(() => {
    let hasReport = false;
    let hasVisit = false;
    for (const p of numericPoints) {
      if (!p.record_type) continue;
      if (p.record_type === "report") hasReport = true;
      else hasVisit = true;
    }
    return hasReport && hasVisit;
  }, [numericPoints]);

  const refBandState = useMemo(() => {
    const nonEmptyRefs = new Set<string>();
    let latest: { low: number | null; high: number | null } = { low: null, high: null };
    for (let i = 0; i < numericPoints.length; i += 1) {
      const p = numericPoints[i];
      if (p.ref_low !== null || p.ref_high !== null) {
        nonEmptyRefs.add(`${p.ref_low ?? ""}|${p.ref_high ?? ""}`);
        latest = { low: p.ref_low, high: p.ref_high };
      }
    }
    return {
      consistent: nonEmptyRefs.size <= 1,
      ref: latest,
    };
  }, [numericPoints]);

  // 关联指标合并对比视图
  if (hasPaired && pairedMode && pairedSeries) {
    return (
      <div className="space-y-3">
        <div className="flex flex-wrap items-center justify-end gap-1.5">
          <div className="inline-flex rounded-md border p-0.5 bg-muted/40">
            <Button
              type="button"
              variant="secondary"
              size="sm"
              className="h-7 px-2.5 text-xs"
              onClick={() => setPairedMode(true)}
            >
              合并对比
            </Button>
            <Button
              type="button"
              variant="ghost"
              size="sm"
              className="h-7 px-2.5 text-xs"
              onClick={() => setPairedMode(false)}
            >
              仅看当前项
            </Button>
          </div>
        </div>
        <PairedMultiSeriesChart
          title={pairGroupTitle ?? "关联指标对比"}
          seriesList={pairedSeries}
          fallbackUnit={unit}
        />
      </div>
    );
  }

  // 非定量：半定量状态轨道图
  if (numericPoints.length === 0 && valueType === "semi_quant") {
    return <SemiQuantTrackView points={points} />;
  }

  // 非定量：影像/功能/查体长文字时间线与双期对比
  if (numericPoints.length === 0 && valueType === "text") {
    return <TextTimelineView points={points} />;
  }

  if (numericPoints.length === 0) {
    // 兜底：无数值数据时根据文本长度判断展示轨道图或文字时间线
    const hasLongText = points.some((p) => p.value_text.trim().length > 12);
    if (points.length > 0) {
      return hasLongText ? (
        <TextTimelineView points={points} />
      ) : (
        <SemiQuantTrackView points={points} />
      );
    }
    return (
      <div className="rounded-lg border border-dashed p-6 text-center text-sm text-muted-foreground">
        该指标暂无可用于绘制趋势曲线的数值型数据，请查看下方历史明细。
      </div>
    );
  }

  const plotW = WIDTH - PAD_LEFT - PAD_RIGHT;
  const plotH = HEIGHT - PAD_TOP - PAD_BOTTOM;

  const latestRef = refBandState.ref;
  const vals = numericPoints.map((p) => p.value_num);
  if (refBandState.consistent) {
    if (latestRef.low !== null) vals.push(latestRef.low);
    if (latestRef.high !== null) vals.push(latestRef.high);
  }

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

  const hasBand = refBandState.consistent && (latestRef.low !== null || latestRef.high !== null);
  const bandTop = latestRef.high !== null ? toY(latestRef.high) : PAD_TOP;
  const bandBottom = latestRef.low !== null ? toY(latestRef.low) : PAD_TOP + plotH;
  const clampedTop = Math.max(PAD_TOP, bandTop);
  const clampedBottom = Math.min(PAD_TOP + plotH, bandBottom);
  const selectedConvHint = selected ? formatConversionHint(selected) : null;

  return (
    <div className="space-y-3">
      {hasPaired && (
        <div className="flex flex-wrap items-center justify-end gap-1.5">
          <div className="inline-flex rounded-md border p-0.5 bg-muted/40">
            <Button
              type="button"
              variant="ghost"
              size="sm"
              className="h-7 px-2.5 text-xs"
              onClick={() => setPairedMode(true)}
            >
              合并对比
            </Button>
            <Button
              type="button"
              variant="secondary"
              size="sm"
              className="h-7 px-2.5 text-xs"
              onClick={() => setPairedMode(false)}
            >
              仅看当前项
            </Button>
          </div>
        </div>
      )}

      {distinctUnits.length > 1 && (
        <div className="rounded-lg border border-amber-500/40 bg-amber-500/10 px-3 py-2 text-xs text-amber-700 dark:text-amber-300 flex items-start gap-2">
          <AlertTriangle className="size-4 shrink-0 mt-0.5" />
          <span>
            历史记录存在不同单位（{distinctUnits.join(" / ")}
            ），暂无法直接折算，请注意核对下方各期原单位。
          </span>
        </div>
      )}

      {!refBandState.consistent && (
        <div className="text-xs text-muted-foreground">
          各期参考区间不同，已按原报告标准分别判定状态（未统一叠加单一参考带）。
        </div>
      )}

      <div className="rounded-lg border bg-card p-3 overflow-x-auto">
        <svg
          viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
          className="w-full min-w-[320px] h-auto"
          role="img"
          aria-label="指标历年变化趋势图"
        >
          {/* 正常参考区间阴影带（仅跨期一致时绘制） */}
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
          {refBandState.consistent && latestRef.high !== null && (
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
          {refBandState.consistent && latestRef.low !== null && (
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

          {/* 折线（单位不一致时不强行连线避免误导） */}
          {numericPoints.length > 1 && distinctUnits.length <= 1 && (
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
            const isVisitPt = Boolean(
              hasMixedSource && p.record_type && p.record_type !== "report",
            );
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
                {isVisitPt && (
                  <circle
                    cx={cx}
                    cy={cy}
                    r={isSelected ? 10 : 8}
                    fill="none"
                    stroke={pointColor(p.status)}
                    strokeWidth={1.5}
                    strokeDasharray="2 2"
                    pointerEvents="none"
                  />
                )}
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
        {hasMixedSource && (
          <div className="mt-1.5 text-[11px] text-muted-foreground text-right">
            实心点：体检 · 虚线环：门诊复查
          </div>
        )}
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
              {indicatorSourceLabel(selected.record_type) && (
                <Badge variant="outline" className="text-[11px]">
                  {indicatorSourceLabel(selected.record_type)}
                </Badge>
              )}
              {selectedConvHint && (
                <span className="text-xs text-muted-foreground">({selectedConvHint})</span>
              )}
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
