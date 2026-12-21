import { Loader2, Search } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";

import { membersApi } from "@/api/client";
import { IndicatorTrendChart } from "@/components/IndicatorTrendChart";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import {
  formatConversionHint,
  formatIndicatorValue,
  getSummaryCountForScope,
  getSummaryGroupsForScope,
  INDICATOR_STATUS_LABELS,
  type IndicatorScope,
  type IndicatorTrend,
  indicatorSourceLabel,
  isAbnormalStatus,
  isLongIndicatorValue,
  type Member,
  type MemberIndicatorsSummary,
  statusBadgeVariant,
} from "@/types";

const SCOPE_ORDER: IndicatorScope[] = ["checkup", "followup", "visit_once"];

function parseScopeParam(raw: string | null): IndicatorScope | null {
  if (raw === "checkup" || raw === "followup" || raw === "visit_once") return raw;
  return null;
}

function pickInitialScope(
  data: MemberIndicatorsSummary,
  targetName: string,
  onlyAbn: boolean,
): IndicatorScope {
  if (targetName) {
    for (const s of SCOPE_ORDER) {
      const grps = getSummaryGroupsForScope(data, s);
      if (grps.some((g) => g.items.some((item) => item.canonical_name === targetName))) {
        return s;
      }
    }
  }
  const hasAny = (s: IndicatorScope) => getSummaryGroupsForScope(data, s).length > 0;
  const hasAbnormal = (s: IndicatorScope) =>
    getSummaryGroupsForScope(data, s).some((g) => g.items.some((i) => isAbnormalStatus(i.status)));
  if (onlyAbn && !hasAbnormal("checkup") && hasAbnormal("followup")) return "followup";
  if (!hasAny("checkup") && hasAny("followup")) return "followup";
  if (!hasAny("checkup") && hasAny("visit_once")) return "visit_once";
  return "checkup";
}

function pickDefaultName(data: MemberIndicatorsSummary, s: IndicatorScope): string {
  const grps = getSummaryGroupsForScope(data, s);
  const all = grps.flatMap((g) => g.items);
  const firstAbn = all.find((i) => isAbnormalStatus(i.status));
  return (firstAbn ?? all[0])?.canonical_name ?? "";
}

export function IndicatorsPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const initialMemberParam = useRef(searchParams.get("member_id") ?? "");
  const initialNameParam = useRef(searchParams.get("name") ?? "");
  const initialTabParam = useRef<IndicatorScope | null>(parseScopeParam(searchParams.get("tab")));
  const explicitTabRef = useRef<boolean>(initialTabParam.current !== null);
  const initialOnlyAbnormal = searchParams.get("only_abnormal") === "1";
  const onlyAbnormalRef = useRef<boolean>(initialOnlyAbnormal);

  const [members, setMembers] = useState<Member[]>([]);
  const [memberId, setMemberId] = useState(initialMemberParam.current);
  const [scope, setScope] = useState<IndicatorScope>(initialTabParam.current ?? "checkup");
  const [selectedName, setSelectedName] = useState(initialNameParam.current);
  const [summary, setSummary] = useState<MemberIndicatorsSummary | null>(null);
  const [trend, setTrend] = useState<IndicatorTrend | null>(null);
  const [trendLoading, setTrendLoading] = useState(false);
  const [trendError, setTrendError] = useState<string | null>(null);
  const [trendDialogOpen, setTrendDialogOpen] = useState(false);
  const [onlyAbnormal, setOnlyAbnormal] = useState(initialOnlyAbnormal);
  const [onlyMulti, setOnlyMulti] = useState(false);
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    membersApi
      .list()
      .then((list) => {
        if (!active) return;
        setMembers(list);
        if (!initialMemberParam.current && list.length > 0) {
          setMemberId((prev) => prev || list[0].id);
        } else if (list.length === 0) {
          setLoading(false);
        }
      })
      .catch((err: unknown) => {
        if (!active) return;
        setError(err instanceof Error ? err.message : "加载成员列表失败");
        setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (!memberId) return;
    let active = true;
    setLoading(true);
    setError(null);
    // 切换成员时先清空旧成员指标，防止请求失败时错显上一位家人数据
    setSummary(null);
    setTrend(null);
    setTrendError(null);
    membersApi
      .getIndicators(memberId)
      .then((data) => {
        if (!active) return;
        setSummary(data);
        const resolvedScope =
          explicitTabRef.current && initialTabParam.current
            ? initialTabParam.current
            : pickInitialScope(data, initialNameParam.current, onlyAbnormalRef.current);
        setScope(resolvedScope);
        initialTabParam.current = resolvedScope;
        setSelectedName((prev) => {
          const scopeGroups = getSummaryGroupsForScope(data, resolvedScope);
          const exists =
            prev && scopeGroups.some((g) => g.items.some((item) => item.canonical_name === prev));
          if (exists) return prev;
          return pickDefaultName(data, resolvedScope);
        });
        initialNameParam.current = "";
      })
      .catch((err: unknown) => {
        if (active) setError(err instanceof Error ? err.message : "加载指标汇总失败");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [memberId]);

  useEffect(() => {
    if (!memberId || !selectedName) {
      setTrend(null);
      setTrendError(null);
      setTrendLoading(false);
      return;
    }
    let active = true;
    setTrend(null);
    setTrendError(null);
    setTrendLoading(true);
    membersApi
      .getIndicatorTrend(memberId, selectedName)
      .then((data) => {
        if (active) setTrend(data);
      })
      .catch((err: unknown) => {
        if (!active) return;
        setTrend(null);
        setTrendError(err instanceof Error ? err.message : "加载指标趋势失败");
      })
      .finally(() => {
        if (active) setTrendLoading(false);
      });
    return () => {
      active = false;
    };
  }, [memberId, selectedName]);

  const handleScopeChange = (nextRaw: string) => {
    const nextScope = parseScopeParam(nextRaw) ?? "checkup";
    explicitTabRef.current = true;
    initialTabParam.current = nextScope;
    setScope(nextScope);
    const nextName = summary
      ? getSummaryGroupsForScope(summary, nextScope).some((g) =>
          g.items.some((i) => i.canonical_name === selectedName),
        )
        ? selectedName
        : pickDefaultName(summary, nextScope)
      : "";
    setSelectedName(nextName);
    const nextParams: Record<string, string> = { tab: nextScope };
    if (memberId) nextParams.member_id = memberId;
    if (nextName) nextParams.name = nextName;
    if (onlyAbnormal) nextParams.only_abnormal = "1";
    setSearchParams(nextParams, { replace: true });
  };

  const handleSelectIndicator = (name: string) => {
    setSelectedName(name);
    const nextParams: Record<string, string> = { member_id: memberId, name, tab: scope };
    if (onlyAbnormal) {
      nextParams.only_abnormal = "1";
    }
    setSearchParams(nextParams, { replace: true });
    if (
      typeof window !== "undefined" &&
      typeof window.matchMedia === "function" &&
      window.matchMedia("(max-width: 1023px)").matches
    ) {
      setTrendDialogOpen(true);
    }
  };

  const renderTrendBody = () => {
    if (trendLoading) {
      return (
        <div className="py-10 flex items-center justify-center gap-2 text-sm text-muted-foreground">
          <Loader2 className="size-4 animate-spin" />
          正在加载指标趋势…
        </div>
      );
    }
    if (trendError) {
      return (
        <div className="rounded-lg border border-destructive/40 bg-destructive/10 px-4 py-3 text-sm text-destructive">
          {trendError}
        </div>
      );
    }
    if (!trend) return null;
    const isTextTimeline =
      trend.value_type === "text" && !trend.points.some((p) => p.value_num !== null);
    return (
      <div className="space-y-4">
        <IndicatorTrendChart
          key={trend.canonical_name}
          points={trend.points}
          unit={trend.unit}
          valueType={trend.value_type}
          pairGroupTitle={trend.pair_group_title}
          pairedSeries={trend.paired_series}
        />

        {!isTextTimeline && (
          <div className="space-y-2">
            <div className="text-sm font-medium">历史检测明细</div>
            <div className="divide-y rounded-lg border">
              {trend.points
                .slice()
                .reverse()
                .map((p) => {
                  const valueDisplay = formatIndicatorValue(p.value_text, p.unit);
                  const isLong = isLongIndicatorValue(p.value_text, p.unit);
                  const convHint = formatConversionHint(p);
                  const srcLabel = indicatorSourceLabel(p.record_type);
                  return (
                    <div key={p.id} className="px-3 py-2 text-sm min-w-0">
                      {isLong ? (
                        <div className="space-y-1.5 min-w-0">
                          <div className="flex items-start justify-between gap-2 min-w-0">
                            <div className="min-w-0 flex-1">
                              <div className="font-medium break-words">
                                {p.measured_at}
                                {p.hospital ? ` · ${p.hospital}` : ""}
                              </div>
                              <Link
                                to={`/records/${p.record_id}`}
                                className="text-xs text-primary hover:underline break-words"
                              >
                                {p.record_title ?? "查看原报告"}
                              </Link>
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
                          <div className="rounded-md bg-muted/40 px-2.5 py-1.5 text-sm leading-relaxed break-words whitespace-pre-wrap text-foreground">
                            {valueDisplay}
                          </div>
                        </div>
                      ) : (
                        <div className="flex items-center justify-between gap-2 min-w-0">
                          <div className="min-w-0 flex-1">
                            <div className="font-medium truncate">
                              {p.measured_at}
                              {p.hospital ? ` · ${p.hospital}` : ""}
                            </div>
                            <div className="text-xs text-muted-foreground truncate">
                              <Link
                                to={`/records/${p.record_id}`}
                                className="text-primary hover:underline"
                              >
                                {p.record_title ?? "查看原报告"}
                              </Link>
                              {p.raw_name && p.raw_name !== trend.canonical_name
                                ? ` · 原项：${p.raw_name}`
                                : ""}
                              {convHint ? ` · ${convHint}` : ""}
                            </div>
                          </div>
                          <div className="flex items-center gap-1.5 shrink-0">
                            <span className="font-semibold">{valueDisplay}</span>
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
                      )}
                    </div>
                  );
                })}
            </div>
          </div>
        )}
      </div>
    );
  };

  const handleToggleOnlyAbnormal = (checked: boolean) => {
    onlyAbnormalRef.current = checked;
    setOnlyAbnormal(checked);
    const nextParams: Record<string, string> = {};
    if (memberId) nextParams.member_id = memberId;
    if (selectedName) nextParams.name = selectedName;
    if (explicitTabRef.current) nextParams.tab = scope;
    if (checked) nextParams.only_abnormal = "1";
    setSearchParams(nextParams, { replace: true });
  };

  const handleSelectMember = (nextId: string) => {
    setMemberId(nextId);
    setSelectedName("");
    initialNameParam.current = "";
    explicitTabRef.current = false;
    initialTabParam.current = null;
    const nextParams: Record<string, string> = { member_id: nextId };
    if (onlyAbnormalRef.current) nextParams.only_abnormal = "1";
    setSearchParams(nextParams, { replace: true });
  };

  const kw = query.trim().toLowerCase();
  const activeGroups = summary ? getSummaryGroupsForScope(summary, scope) : [];
  const checkupCount = summary ? getSummaryCountForScope(summary, "checkup") : 0;
  const followupCount = summary ? getSummaryCountForScope(summary, "followup") : 0;
  const visitOnceCount = summary ? getSummaryCountForScope(summary, "visit_once") : 0;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">健康指标与趋势</h1>
          <p className="text-sm text-muted-foreground mt-1">
            体检基线与专科复查分栏管理，跨医院自动归并同义指标并合并趋势曲线
          </p>
        </div>
      </div>

      {/* 筛选控制条 */}
      <Card>
        <CardContent className="flex flex-wrap items-end gap-4">
          <div className="space-y-1 min-w-[160px]">
            <Label htmlFor="ind-page-member" className="text-xs text-muted-foreground">
              家庭成员
            </Label>
            <select
              id="ind-page-member"
              value={memberId}
              onChange={(e) => handleSelectMember(e.target.value)}
              className="h-9 w-full rounded-md border border-input bg-background px-3 text-sm"
            >
              {members.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.name}
                </option>
              ))}
            </select>
          </div>

          <div className="space-y-1 flex-1 min-w-[180px]">
            <Label htmlFor="ind-page-q" className="text-xs text-muted-foreground">
              搜索指标名
            </Label>
            <div className="relative">
              <Search className="size-4 text-muted-foreground absolute left-2.5 top-1/2 -translate-y-1/2" />
              <Input
                id="ind-page-q"
                placeholder="如：空腹血糖 / ALT / 胆固醇"
                className="pl-8"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
              />
            </div>
          </div>

          <div className="flex items-center gap-2 h-9">
            <Switch
              id="ind-page-abnormal"
              checked={onlyAbnormal}
              onCheckedChange={handleToggleOnlyAbnormal}
            />
            <Label htmlFor="ind-page-abnormal">仅看异常</Label>
          </div>

          {scope === "checkup" && (
            <div className="flex items-center gap-2 h-9">
              <Switch id="ind-page-multi" checked={onlyMulti} onCheckedChange={setOnlyMulti} />
              <Label htmlFor="ind-page-multi">仅看多次</Label>
            </div>
          )}
        </CardContent>
      </Card>

      {summary && summary.total_count > 0 && (
        <div className="space-y-2">
          <Tabs value={scope} onValueChange={handleScopeChange}>
            <TabsList className="w-full sm:w-auto max-w-full overflow-x-auto justify-start">
              <TabsTrigger value="checkup">常规体检 ({checkupCount})</TabsTrigger>
              <TabsTrigger value="followup">专科随访 ({followupCount})</TabsTrigger>
              <TabsTrigger value="visit_once">单次就诊检查 ({visitOnceCount})</TabsTrigger>
            </TabsList>
          </Tabs>
          {scope === "followup" && (
            <p className="text-xs text-muted-foreground">
              收录门诊/检查出现 ≥ 2 次的连续复查指标，跨体检与门诊的记录合并为同一条趋势线。
            </p>
          )}
          {scope === "visit_once" && (
            <p className="text-xs text-muted-foreground">
              仅在单次门诊/检查中出现的项目（如急性期检查），默认不计入首页与成员异常指标总数。
            </p>
          )}
        </div>
      )}

      {error && (
        <div className="rounded-lg border border-destructive/40 bg-destructive/10 px-4 py-3 text-sm text-destructive">
          {error}
        </div>
      )}

      {loading ? (
        <div className="h-64 rounded-xl bg-muted animate-pulse" />
      ) : members.length === 0 ? (
        <Card>
          <CardContent className="py-10 text-center text-sm text-muted-foreground">
            请先在「成员」页添加家庭成员。
          </CardContent>
        </Card>
      ) : !summary || summary.total_count === 0 ? (
        <Card>
          <CardContent className="py-10 text-center text-sm text-muted-foreground">
            该成员暂无体检指标数据，请先上传体检报告或录入检验指标。
          </CardContent>
        </Card>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
          {/* 左栏：分类指标列表 */}
          <div className="lg:col-span-5 space-y-3">
            {activeGroups.length === 0 ? (
              <Card>
                <CardContent className="py-8 text-center text-sm text-muted-foreground">
                  {scope === "followup"
                    ? "暂无门诊/检查连续复查（≥ 2 次）指标。"
                    : scope === "visit_once"
                      ? "暂无单次就诊检查指标。"
                      : "暂无常规体检指标。"}
                </CardContent>
              </Card>
            ) : (
              activeGroups.map((group) => {
                const items = group.items.filter((ind) => {
                  if (onlyAbnormal && !isAbnormalStatus(ind.status)) return false;
                  if (scope === "checkup" && onlyMulti && (ind.record_count ?? 0) < 2) return false;
                  if (!kw) return true;
                  return (
                    ind.canonical_name.toLowerCase().includes(kw) ||
                    ind.name.toLowerCase().includes(kw) ||
                    (ind.code ?? "").toLowerCase().includes(kw)
                  );
                });
                if (items.length === 0) return null;
                return (
                  <Card key={group.category}>
                    <CardHeader className="pb-2">
                      <CardTitle className="text-sm">{group.category}</CardTitle>
                    </CardHeader>
                    <CardContent className="divide-y">
                      {items.map((ind) => {
                        const active = ind.canonical_name === selectedName;
                        const valueDisplay = formatIndicatorValue(ind.value_text, ind.unit);
                        const isLong = isLongIndicatorValue(ind.value_text, ind.unit);
                        const recCount = ind.record_count ?? 0;
                        const isMixed = (ind.report_count ?? 0) >= 1 && (ind.visit_count ?? 0) >= 1;
                        return (
                          <button
                            key={ind.id}
                            type="button"
                            onClick={() => handleSelectIndicator(ind.canonical_name)}
                            className={`w-full py-2 px-2 rounded text-left min-w-0 overflow-hidden transition-colors cursor-pointer ${
                              active ? "bg-primary/10" : "hover:bg-accent/50"
                            }`}
                          >
                            {isLong ? (
                              <div className="min-w-0 space-y-1">
                                <div className="flex items-start justify-between gap-2 min-w-0">
                                  <div className="text-sm font-medium truncate min-w-0 flex-1">
                                    {ind.canonical_name}
                                  </div>
                                  <Badge
                                    variant={statusBadgeVariant(ind.status)}
                                    className="shrink-0"
                                  >
                                    {INDICATOR_STATUS_LABELS[ind.status]}
                                  </Badge>
                                </div>
                                <div className="text-xs font-medium text-foreground/90 leading-relaxed line-clamp-2 break-words">
                                  {valueDisplay}
                                </div>
                                <div className="flex items-center gap-1.5 text-xs text-muted-foreground truncate">
                                  <span>{ind.measured_at ?? "近期"}</span>
                                  {recCount >= 2 && (
                                    <span className="font-medium text-foreground/70">
                                      ×{recCount}
                                    </span>
                                  )}
                                  {isMixed && (
                                    <Badge variant="outline" className="text-[10px] py-0 px-1.5">
                                      体检+门诊
                                    </Badge>
                                  )}
                                </div>
                              </div>
                            ) : (
                              <div className="flex items-center justify-between gap-2 min-w-0">
                                <div className="min-w-0 flex-1">
                                  <div className="text-sm font-medium truncate">
                                    {ind.canonical_name}
                                  </div>
                                  <div className="flex items-center gap-1.5 text-xs text-muted-foreground truncate">
                                    <span>{ind.measured_at ?? "近期"}</span>
                                    {recCount >= 2 && (
                                      <span className="font-medium text-foreground/70">
                                        ×{recCount}
                                      </span>
                                    )}
                                    {isMixed && (
                                      <Badge variant="outline" className="text-[10px] py-0 px-1.5">
                                        体检+门诊
                                      </Badge>
                                    )}
                                  </div>
                                </div>
                                <div className="flex items-center gap-1.5 shrink-0 max-w-[55%]">
                                  <span className="text-sm font-semibold truncate">
                                    {valueDisplay}
                                  </span>
                                  <Badge
                                    variant={statusBadgeVariant(ind.status)}
                                    className="shrink-0"
                                  >
                                    {INDICATOR_STATUS_LABELS[ind.status]}
                                  </Badge>
                                </div>
                              </div>
                            )}
                          </button>
                        );
                      })}
                    </CardContent>
                  </Card>
                );
              })
            )}
          </div>

          {/* 右栏：历年趋势图与明细（窄屏 < 1024px 置顶展示，桌面端保持右侧吸顶） */}
          <div
            data-testid="indicator-trend-panel"
            className="order-first lg:order-none lg:col-span-7 lg:sticky lg:top-6 space-y-4"
          >
            {trendLoading ? (
              <Card>
                <CardContent>{renderTrendBody()}</CardContent>
              </Card>
            ) : trendError ? (
              renderTrendBody()
            ) : trend ? (
              <Card>
                <CardHeader>
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <CardTitle className="text-lg">{trend.canonical_name}</CardTitle>
                      <p className="text-xs text-muted-foreground mt-1">
                        {trend.category} · 共 {trend.points.length} 次记录
                        {trend.unit ? ` · 单位：${trend.unit}` : ""}
                      </p>
                    </div>
                  </div>
                </CardHeader>
                <CardContent>{renderTrendBody()}</CardContent>
              </Card>
            ) : (
              <Card>
                <CardContent className="py-12 text-center text-sm text-muted-foreground">
                  点击列表任意指标查看历年变化曲线
                </CardContent>
              </Card>
            )}
          </div>
        </div>
      )}

      {/* 窄屏点击指标弹窗：免去滚回顶部，关闭后保留原滚动位置 */}
      <Dialog open={trendDialogOpen} onOpenChange={setTrendDialogOpen}>
        <DialogContent className="max-w-2xl max-h-[85vh] overflow-y-auto">
          <DialogHeader>
            <DialogTitle>{trend?.canonical_name ?? selectedName ?? "指标趋势"}</DialogTitle>
            {trend && (
              <p className="text-xs text-muted-foreground">
                {trend.category} · 共 {trend.points.length} 次记录
                {trend.unit ? ` · 单位：${trend.unit}` : ""}
              </p>
            )}
          </DialogHeader>
          {renderTrendBody()}
        </DialogContent>
      </Dialog>
    </div>
  );
}
