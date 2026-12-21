import { Activity, ArrowLeft, Edit3, HeartPulse, Pill, Plus, Trash2 } from "lucide-react";
import { type FormEvent, useCallback, useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import { medicationsApi, membersApi, symptomsApi } from "@/api/client";
import { IndicatorTrendChart } from "@/components/IndicatorTrendChart";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import {
  calcAge,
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
  type MedicalRecord,
  type Medication,
  type Member,
  type MemberIndicatorsSummary,
  RECORD_TYPE_LABELS,
  type SymptomLog,
  statusBadgeVariant,
} from "@/types";

export function MemberDetailPage() {
  const { id } = useParams();
  const navigate = useNavigate();
  const mountedRef = useRef(true);
  const loadSeqRef = useRef(0);
  const trendSeqRef = useRef(0);

  const [member, setMember] = useState<Member | null>(null);
  const [records, setRecords] = useState<MedicalRecord[]>([]);
  const [summary, setSummary] = useState<MemberIndicatorsSummary | null>(null);
  const [symptoms, setSymptoms] = useState<SymptomLog[]>([]);
  const [medications, setMedications] = useState<Medication[]>([]);
  const [activeTab, setActiveTab] = useState("records");
  const [indicatorScope, setIndicatorScope] = useState<IndicatorScope>("checkup");
  const [onlyAbnormal, setOnlyAbnormal] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [trendOpen, setTrendOpen] = useState(false);
  const [trend, setTrend] = useState<IndicatorTrend | null>(null);

  // 快速添加用药
  const [medOpen, setMedOpen] = useState(false);
  const [savingMed, setSavingMed] = useState(false);
  const [medError, setMedError] = useState<string | null>(null);
  const [medName, setMedName] = useState("");
  const [medDosage, setMedDosage] = useState("");
  const [medFreq, setMedFreq] = useState("");
  const [medStart, setMedStart] = useState("");
  const [medNotes, setMedNotes] = useState("");

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      loadSeqRef.current += 1;
      trendSeqRef.current += 1;
    };
  }, []);

  const loadAll = useCallback(
    async ({ silent = false }: { silent?: boolean } = {}) => {
      if (!id) return;
      const seq = loadSeqRef.current + 1;
      loadSeqRef.current = seq;
      if (!silent) setLoading(true);
      setError(null);
      try {
        const [m, r, s, sym, med] = await Promise.all([
          membersApi.get(id),
          membersApi.getRecords(id),
          membersApi.getIndicators(id),
          membersApi.getSymptoms(id),
          membersApi.getMedications(id),
        ]);
        if (!mountedRef.current || loadSeqRef.current !== seq) return;
        setMember(m);
        setRecords(r);
        setSummary(s);
        if (!silent) {
          if (getSummaryGroupsForScope(s, "checkup").length > 0) {
            setIndicatorScope("checkup");
          } else if (getSummaryGroupsForScope(s, "followup").length > 0) {
            setIndicatorScope("followup");
          } else if (getSummaryGroupsForScope(s, "visit_once").length > 0) {
            setIndicatorScope("visit_once");
          } else {
            setIndicatorScope("checkup");
          }
        }
        setSymptoms(sym);
        setMedications(med);
      } catch (err) {
        if (!mountedRef.current || loadSeqRef.current !== seq) return;
        setError(err instanceof Error ? err.message : "加载成员档案失败");
      } finally {
        if (mountedRef.current && loadSeqRef.current === seq) {
          setLoading(false);
        }
      }
    },
    [id],
  );

  useEffect(() => {
    setMember(null);
    void loadAll();
  }, [loadAll]);

  const openTrend = async (canonicalName: string) => {
    if (!id) return;
    const seq = trendSeqRef.current + 1;
    trendSeqRef.current = seq;
    setError(null);
    try {
      const data = await membersApi.getIndicatorTrend(id, canonicalName);
      if (!mountedRef.current || trendSeqRef.current !== seq) return;
      setTrend(data);
      setTrendOpen(true);
    } catch (err) {
      if (!mountedRef.current || trendSeqRef.current !== seq) return;
      setError(err instanceof Error ? err.message : "加载趋势失败");
    }
  };

  const handleAddMedication = async (e: FormEvent) => {
    e.preventDefault();
    if (!id || !medName.trim() || savingMed) return;
    setMedError(null);
    setSavingMed(true);
    try {
      await medicationsApi.create({
        member_id: id,
        name: medName.trim(),
        dosage: medDosage.trim() || null,
        frequency: medFreq.trim() || null,
        start_date: medStart || null,
        notes: medNotes.trim() || null,
        is_active: true,
      });
      if (!mountedRef.current) return;
      setMedName("");
      setMedDosage("");
      setMedFreq("");
      setMedStart("");
      setMedNotes("");
      setMedOpen(false);
      await loadAll({ silent: true });
    } catch (err) {
      if (mountedRef.current) {
        setMedError(err instanceof Error ? err.message : "添加用药失败");
      }
    } finally {
      if (mountedRef.current) setSavingMed(false);
    }
  };

  const toggleMedActive = async (med: Medication) => {
    setError(null);
    try {
      await medicationsApi.update(med.id, { is_active: !med.is_active });
      await loadAll({ silent: true });
    } catch (err) {
      if (mountedRef.current) {
        setError(err instanceof Error ? err.message : "更新用药状态失败");
      }
    }
  };

  const deleteMed = async (medId: string) => {
    setError(null);
    try {
      await medicationsApi.delete(medId);
      await loadAll({ silent: true });
    } catch (err) {
      if (mountedRef.current) {
        setError(err instanceof Error ? err.message : "删除用药失败");
      }
    }
  };

  const deleteSymptom = async (symId: string) => {
    setError(null);
    try {
      await symptomsApi.delete(symId);
      await loadAll({ silent: true });
    } catch (err) {
      if (mountedRef.current) {
        setError(err instanceof Error ? err.message : "删除症状失败");
      }
    }
  };

  if (loading) {
    return <div className="h-64 rounded-xl bg-muted animate-pulse" />;
  }
  if (!member) {
    return (
      <div className="text-center py-12 space-y-3">
        <p className="text-sm text-muted-foreground">{error ?? "成员不存在"}</p>
        <Button variant="outline" onClick={() => navigate("/members")}>
          返回成员列表
        </Button>
      </div>
    );
  }

  const age = calcAge(member.birthday);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <Button
            variant="ghost"
            size="icon"
            onClick={() => navigate("/members")}
            aria-label="返回成员列表"
          >
            <ArrowLeft className="size-4" />
          </Button>
          <h1 className="text-xl font-bold">{member.name} 的健康档案</h1>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button
            variant="outline"
            size="sm"
            onClick={() => navigate(`/members/${member.id}/edit`)}
          >
            <Edit3 className="size-4" />
            编辑档案
          </Button>
          <Button size="sm" onClick={() => navigate(`/records/add?member_id=${member.id}`)}>
            <Plus className="size-4" />
            添加记录
          </Button>
          <Button
            variant="secondary"
            size="sm"
            onClick={() => navigate(`/symptoms/add?member_id=${member.id}`)}
          >
            <HeartPulse className="size-4" />
            记症状
          </Button>
        </div>
      </div>

      {error && (
        <div className="rounded-lg border border-destructive/40 bg-destructive/10 px-4 py-3 text-sm text-destructive">
          {error}
        </div>
      )}

      {/* 个人档案卡 */}
      <Card>
        <CardContent className="space-y-3">
          <div className="flex flex-wrap items-center gap-4">
            <div className="size-14 rounded-full bg-primary/15 text-primary flex items-center justify-center text-xl font-bold">
              {member.name.slice(0, 1)}
            </div>
            <div className="space-y-1">
              <div className="flex items-center gap-2 flex-wrap">
                <span className="text-lg font-semibold">{member.name}</span>
                {member.relation && <Badge variant="secondary">{member.relation}</Badge>}
                {member.gender && (
                  <Badge variant="outline">{member.gender === "male" ? "男" : "女"}</Badge>
                )}
                {age && <Badge variant="outline">{age}</Badge>}
                {member.blood_type && <Badge variant="outline">{member.blood_type}</Badge>}
              </div>
              <div className="text-xs text-muted-foreground">
                共 {records.length} 条记录 · {summary?.total_count ?? 0} 项健康指标 ·{" "}
                {summary?.abnormal_count ?? 0} 项异常
              </div>
            </div>
          </div>

          {(member.allergies || member.chronic_diseases) && (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-2 border-t text-sm">
              {member.allergies && (
                <div className="rounded-md bg-amber-500/10 border border-amber-500/20 px-3 py-2">
                  <span className="font-medium text-amber-600 dark:text-amber-300">过敏史：</span>
                  {member.allergies}
                </div>
              )}
              {member.chronic_diseases && (
                <div className="rounded-md bg-rose-500/10 border border-rose-500/20 px-3 py-2">
                  <span className="font-medium text-rose-600 dark:text-rose-300">慢性病：</span>
                  {member.chronic_diseases}
                </div>
              )}
            </div>
          )}
        </CardContent>
      </Card>

      <Tabs value={activeTab} onValueChange={setActiveTab}>
        <TabsList className="w-full sm:w-auto max-w-full overflow-x-auto justify-start">
          <TabsTrigger value="records">医疗记录 ({records.length})</TabsTrigger>
          <TabsTrigger value="indicators">健康指标 ({summary?.total_count ?? 0})</TabsTrigger>
          <TabsTrigger value="symptoms">症状日记 ({symptoms.length})</TabsTrigger>
          <TabsTrigger value="medications">用药记录 ({medications.length})</TabsTrigger>
        </TabsList>

        <TabsContent value="records" className="space-y-3">
          {records.length === 0 ? (
            <Card>
              <CardContent className="py-10 text-center text-sm text-muted-foreground">
                暂无医疗记录
              </CardContent>
            </Card>
          ) : (
            <div className="divide-y rounded-xl border bg-card">
              {records.map((rec) => (
                <Link
                  key={rec.id}
                  to={`/records/${rec.id}`}
                  className="flex items-center justify-between gap-3 px-4 py-3 hover:bg-accent/50 transition-colors"
                >
                  <div className="min-w-0">
                    <div className="font-medium text-sm truncate">
                      {rec.title ?? RECORD_TYPE_LABELS[rec.type]}
                    </div>
                    <div className="text-xs text-muted-foreground truncate">
                      {rec.hospital ?? "未填医院"}
                      {rec.visit_date ? ` · ${rec.visit_date}` : ""}
                      {rec.attachments.length > 0 ? ` · ${rec.attachments.length} 个附件` : ""}
                    </div>
                  </div>
                  <div className="flex items-center gap-1.5 shrink-0">
                    {rec.abnormal_count > 0 && (
                      <Badge variant="danger">{rec.abnormal_count} 异常</Badge>
                    )}
                    <Badge variant="secondary">{RECORD_TYPE_LABELS[rec.type]}</Badge>
                  </div>
                </Link>
              ))}
            </div>
          )}
        </TabsContent>

        <TabsContent value="indicators" className="space-y-4">
          {summary && summary.total_count > 0 && (
            <Tabs
              value={indicatorScope}
              onValueChange={(next) => {
                if (next === "checkup" || next === "followup" || next === "visit_once") {
                  setIndicatorScope(next);
                }
              }}
            >
              <TabsList className="w-full sm:w-auto max-w-full overflow-x-auto justify-start">
                <TabsTrigger value="checkup">
                  常规体检 ({getSummaryCountForScope(summary, "checkup")})
                </TabsTrigger>
                <TabsTrigger value="followup">
                  专科随访 ({getSummaryCountForScope(summary, "followup")})
                </TabsTrigger>
                <TabsTrigger value="visit_once">
                  单次就诊检查 ({getSummaryCountForScope(summary, "visit_once")})
                </TabsTrigger>
              </TabsList>
            </Tabs>
          )}
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Switch
                id="member-only-abnormal"
                checked={onlyAbnormal}
                onCheckedChange={setOnlyAbnormal}
              />
              <Label htmlFor="member-only-abnormal">仅看异常项</Label>
            </div>
            <Link
              to={`/indicators?member_id=${member.id}&tab=${indicatorScope}`}
              className="text-xs text-primary hover:underline flex items-center gap-1"
            >
              <Activity className="size-3.5" />
              前往完整趋势页
            </Link>
          </div>

          {!summary || getSummaryGroupsForScope(summary, indicatorScope).length === 0 ? (
            <Card>
              <CardContent className="py-10 text-center text-sm text-muted-foreground">
                {indicatorScope === "followup"
                  ? "暂无门诊/检查连续复查（≥ 2 次）指标"
                  : indicatorScope === "visit_once"
                    ? "暂无单次就诊检查指标"
                    : "暂无结构化健康指标"}
              </CardContent>
            </Card>
          ) : (
            getSummaryGroupsForScope(summary, indicatorScope).map((group) => {
              const items = onlyAbnormal
                ? group.items.filter((i) => isAbnormalStatus(i.status))
                : group.items;
              if (items.length === 0) return null;
              return (
                <Card key={group.category}>
                  <CardHeader className="pb-2">
                    <CardTitle className="text-sm font-semibold">{group.category}</CardTitle>
                  </CardHeader>
                  <CardContent className="divide-y">
                    {items.map((ind) => {
                      const valueDisplay = formatIndicatorValue(ind.value_text, ind.unit);
                      const isLong = isLongIndicatorValue(ind.value_text, ind.unit);
                      const recCount = ind.record_count ?? 0;
                      const isMixed = (ind.report_count ?? 0) >= 1 && (ind.visit_count ?? 0) >= 1;
                      return (
                        <button
                          key={ind.id}
                          type="button"
                          onClick={() => void openTrend(ind.canonical_name)}
                          className="w-full py-2.5 text-left hover:bg-accent/40 px-2 rounded min-w-0 overflow-hidden transition-colors cursor-pointer"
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
                              <div className="flex items-center gap-1.5 text-xs text-muted-foreground min-w-0">
                                <span className="min-w-0 truncate">
                                  {ind.measured_at ?? "近期"}
                                  {ind.ref_range ? ` · 参考 ${ind.ref_range}` : ""}
                                </span>
                                {recCount >= 2 && (
                                  <span className="font-medium text-foreground/70 shrink-0">
                                    ×{recCount}
                                  </span>
                                )}
                                {isMixed && (
                                  <Badge
                                    variant="outline"
                                    className="text-[10px] py-0 px-1.5 shrink-0"
                                  >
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
                                <div className="flex items-center gap-1.5 text-xs text-muted-foreground min-w-0">
                                  <span className="min-w-0 truncate">
                                    {ind.measured_at ?? "近期"}
                                    {ind.ref_range ? ` · 参考 ${ind.ref_range}` : ""}
                                  </span>
                                  {recCount >= 2 && (
                                    <span className="font-medium text-foreground/70 shrink-0">
                                      ×{recCount}
                                    </span>
                                  )}
                                  {isMixed && (
                                    <Badge
                                      variant="outline"
                                      className="text-[10px] py-0 px-1.5 shrink-0"
                                    >
                                      体检+门诊
                                    </Badge>
                                  )}
                                </div>
                              </div>
                              <div className="flex items-center gap-2 shrink-0 max-w-[55%]">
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
        </TabsContent>

        <TabsContent value="symptoms" className="space-y-3">
          {symptoms.length === 0 ? (
            <Card>
              <CardContent className="py-10 text-center text-sm text-muted-foreground">
                暂无症状记录
              </CardContent>
            </Card>
          ) : (
            <div className="space-y-2.5">
              {symptoms.map((sym) => (
                <Card key={sym.id}>
                  <CardContent className="flex items-start justify-between gap-3">
                    <div className="space-y-1">
                      <div className="flex items-center gap-2 flex-wrap">
                        <span className="font-medium text-sm">{sym.symptom}</span>
                        {sym.severity !== null && (
                          <Badge
                            variant={
                              sym.severity >= 7
                                ? "danger"
                                : sym.severity >= 4
                                  ? "warning"
                                  : "success"
                            }
                          >
                            严重度 {sym.severity}/10
                          </Badge>
                        )}
                        {sym.body_parts.map((bp) => (
                          <Badge key={bp} variant="outline">
                            {bp}
                          </Badge>
                        ))}
                      </div>
                      {sym.description && (
                        <p className="text-sm text-muted-foreground">{sym.description}</p>
                      )}
                      <div className="text-xs text-muted-foreground">
                        {sym.logged_at}
                        {sym.triggers ? ` · 诱因：${sym.triggers}` : ""}
                        {sym.relief_methods ? ` · 缓解：${sym.relief_methods}` : ""}
                      </div>
                    </div>
                    <Button
                      variant="ghost"
                      size="icon"
                      className="size-8 text-muted-foreground hover:text-destructive shrink-0"
                      aria-label={`删除症状 ${sym.symptom}`}
                      onClick={() => void deleteSymptom(sym.id)}
                    >
                      <Trash2 className="size-4" />
                    </Button>
                  </CardContent>
                </Card>
              ))}
            </div>
          )}
        </TabsContent>

        <TabsContent value="medications" className="space-y-3">
          <div className="flex justify-end">
            <Button
              size="sm"
              onClick={() => {
                setMedError(null);
                setMedOpen(true);
              }}
            >
              <Pill className="size-4" />
              添加用药
            </Button>
          </div>
          {medications.length === 0 ? (
            <Card>
              <CardContent className="py-10 text-center text-sm text-muted-foreground">
                暂无用药记录
              </CardContent>
            </Card>
          ) : (
            <div className="space-y-2.5">
              {medications.map((med) => (
                <Card key={med.id}>
                  <CardContent className="flex items-start justify-between gap-3">
                    <div className="space-y-1">
                      <div className="flex items-center gap-2 flex-wrap">
                        <span className="font-medium text-sm">{med.name}</span>
                        <Badge variant={med.is_active ? "success" : "secondary"}>
                          {med.is_active ? "在用" : "已停用"}
                        </Badge>
                      </div>
                      <div className="text-xs text-muted-foreground">
                        {[med.dosage, med.frequency, med.start_date].filter(Boolean).join(" · ") ||
                          "未填写剂量与频次"}
                      </div>
                      {med.notes && <p className="text-xs text-muted-foreground">{med.notes}</p>}
                    </div>
                    <div className="flex items-center gap-2 shrink-0">
                      <Button variant="outline" size="sm" onClick={() => void toggleMedActive(med)}>
                        {med.is_active ? "停用" : "启用"}
                      </Button>
                      <Button
                        variant="ghost"
                        size="icon"
                        className="size-8 text-muted-foreground hover:text-destructive"
                        aria-label={`删除用药 ${med.name}`}
                        onClick={() => void deleteMed(med.id)}
                      >
                        <Trash2 className="size-4" />
                      </Button>
                    </div>
                  </CardContent>
                </Card>
              ))}
            </div>
          )}
        </TabsContent>
      </Tabs>

      {/* 指标趋势弹窗 */}
      <Dialog
        open={trendOpen}
        onOpenChange={(next) => {
          setTrendOpen(next);
          if (!next) trendSeqRef.current += 1;
        }}
      >
        <DialogContent className="max-w-2xl max-h-[85vh] overflow-y-auto">
          <DialogHeader>
            <DialogTitle>{trend?.canonical_name ?? "指标趋势"}</DialogTitle>
          </DialogHeader>
          {trend && (
            <div className="space-y-4">
              <IndicatorTrendChart
                key={trend.canonical_name}
                points={trend.points}
                unit={trend.unit}
                valueType={trend.value_type}
                pairGroupTitle={trend.pair_group_title}
                pairedSeries={trend.paired_series}
              />
              {!(
                trend.value_type === "text" && !trend.points.some((p) => p.value_num !== null)
              ) && (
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
                                    <Badge
                                      variant={statusBadgeVariant(p.status)}
                                      className="shrink-0"
                                    >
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
                                  <Badge
                                    variant={statusBadgeVariant(p.status)}
                                    className="shrink-0"
                                  >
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
          )}
        </DialogContent>
      </Dialog>

      {/* 添加用药弹窗 */}
      <Dialog open={medOpen} onOpenChange={(next) => !next && !savingMed && setMedOpen(false)}>
        <DialogContent showCloseButton={!savingMed}>
          <DialogHeader>
            <DialogTitle>添加用药记录</DialogTitle>
          </DialogHeader>
          <form onSubmit={(e) => void handleAddMedication(e)} className="space-y-3">
            {medError && (
              <div className="rounded-lg border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm text-destructive">
                {medError}
              </div>
            )}
            <div className="space-y-1">
              <Label htmlFor="med-name">药品名称</Label>
              <Input
                id="med-name"
                value={medName}
                onChange={(e) => setMedName(e.target.value)}
                required
              />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div className="space-y-1">
                <Label htmlFor="med-dosage">剂量</Label>
                <Input
                  id="med-dosage"
                  placeholder="如：1片 / 10mg"
                  value={medDosage}
                  onChange={(e) => setMedDosage(e.target.value)}
                />
              </div>
              <div className="space-y-1">
                <Label htmlFor="med-freq">频次</Label>
                <Input
                  id="med-freq"
                  placeholder="如：每日一次"
                  value={medFreq}
                  onChange={(e) => setMedFreq(e.target.value)}
                />
              </div>
            </div>
            <div className="space-y-1">
              <Label htmlFor="med-start">开始日期</Label>
              <Input
                id="med-start"
                type="date"
                value={medStart}
                onChange={(e) => setMedStart(e.target.value)}
              />
            </div>
            <div className="space-y-1">
              <Label htmlFor="med-notes">备注</Label>
              <Input
                id="med-notes"
                placeholder="如：饭后服用"
                value={medNotes}
                onChange={(e) => setMedNotes(e.target.value)}
              />
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <Button variant="outline" disabled={savingMed} onClick={() => setMedOpen(false)}>
                取消
              </Button>
              <Button type="submit" disabled={savingMed}>
                {savingMed ? "保存中…" : "保存"}
              </Button>
            </div>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}
