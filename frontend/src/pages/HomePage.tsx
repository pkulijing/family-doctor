import {
  Activity,
  AlertTriangle,
  ChevronRight,
  FileText,
  HeartPulse,
  Layers,
  Plus,
  Upload,
} from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";

import { aiApi, membersApi, recordsApi } from "@/api/client";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  formatIndicatorValue,
  type ImportBatchSummary,
  INDICATOR_STATUS_LABELS,
  type Indicator,
  type MedicalRecord,
  type Member,
  RECORD_TYPE_LABELS,
  statusBadgeVariant,
} from "@/types";

export function HomePage() {
  const navigate = useNavigate();
  const [members, setMembers] = useState<Member[]>([]);
  const [records, setRecords] = useState<MedicalRecord[]>([]);
  const [abnormalList, setAbnormalList] = useState<Indicator[]>([]);
  const [totalAbnormalCount, setTotalAbnormalCount] = useState(0);
  const [activeBatchAlert, setActiveBatchAlert] = useState<ImportBatchSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    async function load() {
      try {
        setLoading(true);
        const [mList, rList, bList] = await Promise.all([
          membersApi.list(),
          recordsApi.list(),
          aiApi.listBatches(5).catch(() => [] as ImportBatchSummary[]),
        ]);
        if (!active) return;
        setMembers(mList);
        setRecords(rList.slice(0, 6));
        const attentionBatch =
          bList.find((b) => b.pending_count + b.processing_count > 0 || b.needs_member_count > 0) ??
          null;
        setActiveBatchAlert(attentionBatch);

        let partialFailed = 0;
        const summaries = await Promise.all(
          mList.map((m) =>
            membersApi.getIndicators(m.id).catch(() => {
              partialFailed += 1;
              return null;
            }),
          ),
        );
        if (!active) return;
        if (partialFailed > 0) {
          setError(`部分成员（${partialFailed} 位）异常指标汇总加载失败，请稍后刷新重试`);
        }
        const allAbnormal = summaries
          .flatMap((s) => s?.abnormal ?? [])
          .sort((a, b) => (b.measured_at ?? "").localeCompare(a.measured_at ?? ""));
        setTotalAbnormalCount(allAbnormal.length);
        setAbnormalList(allAbnormal.slice(0, 6));
      } catch (err) {
        if (!active) return;
        setError(err instanceof Error ? err.message : "加载首页数据失败");
      } finally {
        if (active) setLoading(false);
      }
    }
    void load();
    return () => {
      active = false;
    };
  }, []);

  if (loading) {
    return (
      <div className="space-y-4">
        <div className="h-8 w-40 rounded bg-muted animate-pulse" />
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {[1, 2, 3].map((k) => (
            <div key={k} className="h-24 rounded-xl bg-muted animate-pulse" />
          ))}
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">家庭健康总览</h1>
          <p className="text-sm text-muted-foreground mt-1">
            管理全家人历年体检报告、就诊记录与关键检验指标趋势
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button onClick={() => navigate("/records/add?type=report")}>
            <Upload className="size-4" />
            上传体检报告
          </Button>
          <Button variant="secondary" onClick={() => navigate("/records/batch")}>
            <Layers className="size-4" />
            批量导入照片
          </Button>
          <Button variant="outline" onClick={() => navigate("/records/add")}>
            <Plus className="size-4" />
            添加就诊记录
          </Button>
          <Button variant="ghost" onClick={() => navigate("/symptoms/add")}>
            <HeartPulse className="size-4" />
            记录症状
          </Button>
        </div>
      </div>

      {activeBatchAlert && (
        <Link
          to={`/records/batch/${activeBatchAlert.id}`}
          className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-sky-500/40 bg-sky-500/10 px-4 py-3 text-sm text-sky-700 dark:text-sky-300 hover:bg-sky-500/15 transition-colors"
        >
          <div className="flex items-center gap-2 min-w-0">
            <Layers className="size-4 shrink-0" />
            <span className="truncate">
              {activeBatchAlert.pending_count + activeBatchAlert.processing_count > 0
                ? `批量导入队列正在处理（剩余 ${activeBatchAlert.pending_count + activeBatchAlert.processing_count} 项）`
                : `批量导入有 ${activeBatchAlert.needs_member_count} 项待指派成员`}
            </span>
          </div>
          <span className="text-xs font-medium flex items-center gap-0.5 shrink-0">
            去查看
            <ChevronRight className="size-3.5" />
          </span>
        </Link>
      )}

      {error && (
        <div className="rounded-lg border border-destructive/40 bg-destructive/10 px-4 py-3 text-sm text-destructive">
          {error}
        </div>
      )}

      {/* 异常指标提醒 */}
      {abnormalList.length > 0 && (
        <Card className="border-amber-500/30 bg-amber-500/5">
          <CardHeader className="pb-2 flex-row items-center justify-between gap-2 space-y-0">
            <CardTitle className="text-base flex items-center gap-2 text-amber-600 dark:text-amber-300 min-w-0">
              <AlertTriangle className="size-4 shrink-0" />
              <span className="truncate">
                {totalAbnormalCount > abnormalList.length
                  ? `最近异常指标提醒（共 ${totalAbnormalCount} 项，展示前 ${abnormalList.length} 项）`
                  : `最近异常指标提醒（${totalAbnormalCount} 项）`}
              </span>
            </CardTitle>
            <Link
              to="/indicators?only_abnormal=1"
              className="text-xs font-medium text-amber-700 dark:text-amber-300 hover:underline flex items-center gap-0.5 shrink-0"
            >
              查看全部
              <ChevronRight className="size-3.5" />
            </Link>
          </CardHeader>
          <CardContent className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2.5">
            {abnormalList.map((ind) => {
              const valueDisplay = formatIndicatorValue(ind.value_text, ind.unit);
              return (
                <Link
                  key={ind.id}
                  to={`/indicators?member_id=${encodeURIComponent(ind.member_id)}&name=${encodeURIComponent(ind.canonical_name)}`}
                  className="flex flex-col justify-between gap-1.5 min-w-0 overflow-hidden rounded-lg border bg-card/80 px-3 py-2.5 hover:bg-accent transition-colors"
                >
                  <div className="flex items-start justify-between gap-2 min-w-0">
                    <div
                      className="text-sm font-medium truncate min-w-0 flex-1"
                      title={ind.canonical_name}
                    >
                      {ind.canonical_name}
                    </div>
                    <Badge variant={statusBadgeVariant(ind.status)} className="shrink-0">
                      {INDICATOR_STATUS_LABELS[ind.status]}
                    </Badge>
                  </div>
                  <div
                    className="text-sm font-semibold leading-snug line-clamp-2 break-words"
                    title={valueDisplay}
                  >
                    {valueDisplay}
                  </div>
                  <div className="text-xs text-muted-foreground truncate">
                    {ind.member_name} · {ind.measured_at ?? "近期"}
                  </div>
                </Link>
              );
            })}
          </CardContent>
        </Card>
      )}

      {/* 家庭成员卡片 */}
      <section className="space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-lg font-semibold">家庭成员</h2>
          <Button variant="ghost" size="sm" onClick={() => navigate("/members/add")}>
            <Plus className="size-4" />
            添加成员
          </Button>
        </div>

        {members.length === 0 ? (
          <Card>
            <CardContent className="py-10 text-center space-y-3">
              <p className="text-sm text-muted-foreground">还没有添加家庭成员</p>
              <Button onClick={() => navigate("/members/add")}>添加第一位成员</Button>
            </CardContent>
          </Card>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
            {members.map((member) => (
              <Link key={member.id} to={`/members/${member.id}`} className="group block">
                <Card className="transition-colors group-hover:border-primary/50 h-full">
                  <CardContent className="flex items-center gap-3">
                    <div className="size-11 rounded-full flex items-center justify-center font-semibold text-base shrink-0 bg-primary/15 text-primary">
                      {member.name.slice(0, 1)}
                    </div>
                    <div className="min-w-0 flex-1">
                      <div className="font-medium truncate">{member.name}</div>
                      <div className="text-xs text-muted-foreground truncate">
                        {member.relation ?? "家庭成员"} · {member.record_count} 条记录
                      </div>
                      {member.abnormal_count > 0 && (
                        <Badge variant="danger" className="mt-1">
                          {member.abnormal_count} 项异常
                        </Badge>
                      )}
                    </div>
                    <ChevronRight className="size-4 text-muted-foreground group-hover:translate-x-0.5 transition-transform" />
                  </CardContent>
                </Card>
              </Link>
            ))}
          </div>
        )}
      </section>

      {/* 最近记录 */}
      <section className="space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-lg font-semibold">最近记录</h2>
          <Button variant="ghost" size="sm" onClick={() => navigate("/records")}>
            查看全部
            <ChevronRight className="size-4" />
          </Button>
        </div>

        {records.length === 0 ? (
          <Card>
            <CardContent className="py-10 text-center space-y-3">
              <p className="text-sm text-muted-foreground">暂无体检报告或就诊记录</p>
              <Button variant="outline" onClick={() => navigate("/records/add")}>
                添加第一条记录
              </Button>
            </CardContent>
          </Card>
        ) : (
          <div className="divide-y rounded-xl border bg-card">
            {records.map((rec) => (
              <Link
                key={rec.id}
                to={`/records/${rec.id}`}
                className="flex items-center justify-between gap-3 px-4 py-3 overflow-hidden hover:bg-accent/50 transition-colors"
              >
                <div className="flex items-center gap-3 min-w-0 flex-1">
                  <div className="size-9 rounded-lg bg-muted flex items-center justify-center shrink-0">
                    {rec.type === "report" ? (
                      <Activity className="size-4 text-emerald-500" />
                    ) : (
                      <FileText className="size-4 text-sky-500" />
                    )}
                  </div>
                  <div className="min-w-0">
                    <div className="font-medium text-sm truncate">
                      {rec.title ?? RECORD_TYPE_LABELS[rec.type]}
                    </div>
                    <div className="text-xs text-muted-foreground truncate">
                      {rec.member_name}
                      {rec.hospital ? ` · ${rec.hospital}` : ""}
                      {rec.visit_date ? ` · ${rec.visit_date}` : ""}
                    </div>
                  </div>
                </div>
                <div className="flex items-center gap-2 shrink-0">
                  {rec.abnormal_count > 0 && (
                    <Badge variant="danger">{rec.abnormal_count} 异常</Badge>
                  )}
                  <Badge variant="secondary">{RECORD_TYPE_LABELS[rec.type]}</Badge>
                </div>
              </Link>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
