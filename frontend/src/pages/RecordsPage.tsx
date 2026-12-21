import {
  CheckSquare,
  FileText,
  GitMerge,
  Layers,
  Paperclip,
  Plus,
  Search,
  Square,
} from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";

import { membersApi, recordsApi } from "@/api/client";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { cn } from "@/lib/utils";
import { type MedicalRecord, type Member, RECORD_TYPE_LABELS, type RecordType } from "@/types";

export function RecordsPage() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const [members, setMembers] = useState<Member[]>([]);
  const [records, setRecords] = useState<MedicalRecord[]>([]);
  const [memberId, setMemberId] = useState(searchParams.get("member_id") ?? "");
  const [recordType, setRecordType] = useState(searchParams.get("type") ?? "");
  const [year, setYear] = useState("");
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // 多选手动合并模式
  const [mergeMode, setMergeMode] = useState(false);
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [mergeDialogOpen, setMergeDialogOpen] = useState(false);
  const [targetRecordId, setTargetRecordId] = useState("");
  const [mergeTitle, setMergeTitle] = useState("");
  const [merging, setMerging] = useState(false);
  const [mergeError, setMergeError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    membersApi
      .list()
      .then((list) => {
        if (active) setMembers(list);
      })
      .catch((err: unknown) => {
        if (active) setError(err instanceof Error ? err.message : "加载成员列表失败");
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError(null);
    const timer = window.setTimeout(() => {
      recordsApi
        .list({
          member_id: memberId || undefined,
          type: recordType || undefined,
          year: year || undefined,
          q: query || undefined,
        })
        .then((list) => {
          if (active) setRecords(list);
        })
        .catch((err: unknown) => {
          if (active) setError(err instanceof Error ? err.message : "加载记录失败");
        })
        .finally(() => {
          if (active) setLoading(false);
        });
    }, 150);
    return () => {
      active = false;
      window.clearTimeout(timer);
    };
  }, [memberId, recordType, year, query]);

  const years = useMemo(() => {
    const current = new Date().getFullYear();
    return Array.from({ length: 12 }, (_, idx) => String(current - idx));
  }, []);

  const selectedRecords = useMemo(
    () => records.filter((r) => selectedIds.includes(r.id)),
    [records, selectedIds],
  );
  const selectedMemberIds = useMemo(
    () => new Set(selectedRecords.map((r) => r.member_id)),
    [selectedRecords],
  );
  const crossMemberSelected = selectedMemberIds.size > 1;
  const canOpenMergeDialog = selectedRecords.length >= 2 && !crossMemberSelected;

  const toggleSelect = (id: string) => {
    setSelectedIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id],
    );
  };

  const exitMergeMode = () => {
    setMergeMode(false);
    setSelectedIds([]);
    setMergeDialogOpen(false);
    setMergeError(null);
  };

  const openMergeDialog = () => {
    if (!canOpenMergeDialog) return;
    const priority: Record<RecordType, number> = {
      report: 5,
      diagnosis: 4,
      examination: 3,
      prescription: 2,
      symptom: 1,
    };
    const sorted = selectedRecords.slice().sort((a, b) => {
      const dateA = a.visit_date ?? "9999-99-99";
      const dateB = b.visit_date ?? "9999-99-99";
      if (dateA !== dateB) return dateA.localeCompare(dateB);
      return (priority[b.type] ?? 0) - (priority[a.type] ?? 0);
    });
    const best = sorted[0];
    setTargetRecordId(best.id);
    setMergeTitle(best.title ?? RECORD_TYPE_LABELS[best.type]);
    setMergeError(null);
    setMergeDialogOpen(true);
  };

  const handleConfirmMerge = async () => {
    if (!targetRecordId || merging || !canOpenMergeDialog) return;
    const sourceIds = selectedRecords.map((r) => r.id).filter((rid) => rid !== targetRecordId);
    if (sourceIds.length === 0) return;
    setMergeError(null);
    setMerging(true);
    try {
      const merged = await recordsApi.merge({
        target_record_id: targetRecordId,
        source_record_ids: sourceIds,
        title: mergeTitle.trim() || null,
      });
      navigate(`/records/${merged.id}`, {
        replace: false,
        state: {
          mergeNotice: `已成功将 ${selectedRecords.length} 条记录合并为一条就诊记录。`,
        },
      });
    } catch (err) {
      setMergeError(err instanceof Error ? err.message : "合并记录失败");
    } finally {
      setMerging(false);
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">体检与就诊记录</h1>
          <p className="text-sm text-muted-foreground mt-1">
            支持按医院、标题、正文及体检指标名全文检索
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button
            variant={mergeMode ? "secondary" : "outline"}
            onClick={() => (mergeMode ? exitMergeMode() : setMergeMode(true))}
          >
            <GitMerge className="size-4" />
            {mergeMode ? "退出合并" : "合并记录"}
          </Button>
          <Button variant="outline" onClick={() => navigate("/records/batch")}>
            <Layers className="size-4" />
            批量导入
          </Button>
          <Button onClick={() => navigate("/records/add")}>
            <Plus className="size-4" />
            新建记录
          </Button>
        </div>
      </div>

      {/* 多维筛选条 */}
      <Card>
        <CardContent className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          <div className="space-y-1">
            <Label htmlFor="filter-q" className="text-xs text-muted-foreground">
              关键词
            </Label>
            <div className="relative">
              <Search className="size-4 text-muted-foreground absolute left-2.5 top-1/2 -translate-y-1/2" />
              <Input
                id="filter-q"
                placeholder="医院 / 标题 / 指标名…"
                className="pl-8"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
              />
            </div>
          </div>

          <div className="space-y-1">
            <Label htmlFor="filter-member" className="text-xs text-muted-foreground">
              成员
            </Label>
            <select
              id="filter-member"
              value={memberId}
              onChange={(e) => setMemberId(e.target.value)}
              className="h-9 w-full rounded-md border border-input bg-background px-3 text-sm"
            >
              <option value="">全部成员</option>
              {members.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.name}
                </option>
              ))}
            </select>
          </div>

          <div className="space-y-1">
            <Label htmlFor="filter-type" className="text-xs text-muted-foreground">
              类型
            </Label>
            <select
              id="filter-type"
              value={recordType}
              onChange={(e) => setRecordType(e.target.value)}
              className="h-9 w-full rounded-md border border-input bg-background px-3 text-sm"
            >
              <option value="">全部类型</option>
              {(Object.keys(RECORD_TYPE_LABELS) as RecordType[]).map((k) => (
                <option key={k} value={k}>
                  {RECORD_TYPE_LABELS[k]}
                </option>
              ))}
            </select>
          </div>

          <div className="space-y-1">
            <Label htmlFor="filter-year" className="text-xs text-muted-foreground">
              年份
            </Label>
            <select
              id="filter-year"
              value={year}
              onChange={(e) => setYear(e.target.value)}
              className="h-9 w-full rounded-md border border-input bg-background px-3 text-sm"
            >
              <option value="">全部年份</option>
              {years.map((y) => (
                <option key={y} value={y}>
                  {y} 年
                </option>
              ))}
            </select>
          </div>
        </CardContent>
      </Card>

      {mergeMode && (
        <div className="rounded-lg border border-primary/40 bg-primary/5 px-4 py-3 flex flex-wrap items-center justify-between gap-2 text-sm">
          <div className="space-y-0.5">
            <div>已选择 {selectedRecords.length} 条记录（至少选 2 条同成员记录进行合并）</div>
            {crossMemberSelected && (
              <div className="text-xs text-destructive">
                仅支持合并同一位家庭成员的记录，请取消其他成员的勾选。
              </div>
            )}
          </div>
          <div className="flex items-center gap-2">
            <Button variant="ghost" size="sm" onClick={exitMergeMode}>
              取消
            </Button>
            <Button size="sm" disabled={!canOpenMergeDialog} onClick={openMergeDialog}>
              <GitMerge className="size-4" />
              合并所选（{selectedRecords.length} 条）
            </Button>
          </div>
        </div>
      )}

      {error && (
        <div className="rounded-lg border border-destructive/40 bg-destructive/10 px-4 py-3 text-sm text-destructive">
          {error}
        </div>
      )}

      {loading ? (
        <div className="space-y-2.5">
          {[1, 2, 3].map((k) => (
            <div key={k} className="h-20 rounded-xl bg-muted animate-pulse" />
          ))}
        </div>
      ) : records.length === 0 ? (
        <Card>
          <CardContent className="py-12 text-center space-y-3">
            <p className="text-sm text-muted-foreground">暂无符合条件的记录</p>
            <Button variant="outline" onClick={() => navigate("/records/add")}>
              添加新记录
            </Button>
          </CardContent>
        </Card>
      ) : (
        <div className="space-y-2.5">
          {records.map((rec) => {
            const pdfCount = rec.attachments.filter((a) => a.kind === "pdf").length;
            const checked = selectedIds.includes(rec.id);
            const cardBody = (
              <Card
                className={cn(
                  "transition-colors",
                  mergeMode
                    ? checked
                      ? "border-primary bg-primary/5"
                      : "hover:border-primary/40"
                    : "group-hover:border-primary/40",
                )}
              >
                <CardContent className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                  <div className="flex items-start gap-3 min-w-0">
                    {mergeMode && (
                      <div className="mt-2.5 shrink-0 text-primary">
                        {checked ? (
                          <CheckSquare className="size-5" />
                        ) : (
                          <Square className="size-5 text-muted-foreground" />
                        )}
                      </div>
                    )}
                    <div className="size-10 rounded-lg bg-muted flex items-center justify-center shrink-0 mt-0.5">
                      <FileText className="size-4 text-primary" />
                    </div>
                    <div className="min-w-0 space-y-1">
                      <div className="font-semibold text-sm truncate">
                        {rec.title ?? RECORD_TYPE_LABELS[rec.type]}
                      </div>
                      <div className="text-xs text-muted-foreground flex flex-wrap gap-x-2 gap-y-0.5">
                        <span>{rec.member_name}</span>
                        {rec.hospital && <span>· {rec.hospital}</span>}
                        {rec.department && <span>· {rec.department}</span>}
                        {rec.visit_date && <span>· {rec.visit_date}</span>}
                      </div>
                      {rec.ai_summary && (
                        <p className="text-xs text-muted-foreground line-clamp-1">
                          {rec.ai_summary}
                        </p>
                      )}
                    </div>
                  </div>

                  <div className="flex flex-wrap items-center gap-1.5 shrink-0">
                    {pdfCount > 0 && <Badge variant="info">PDF ×{pdfCount}</Badge>}
                    {rec.attachments.length > 0 && (
                      <Badge variant="outline">
                        <Paperclip className="size-3" />
                        {rec.attachments.length}
                      </Badge>
                    )}
                    {rec.indicator_count > 0 && (
                      <Badge variant="outline">{rec.indicator_count} 项指标</Badge>
                    )}
                    {rec.abnormal_count > 0 && (
                      <Badge variant="danger">{rec.abnormal_count} 异常</Badge>
                    )}
                    <Badge variant="secondary">{RECORD_TYPE_LABELS[rec.type]}</Badge>
                  </div>
                </CardContent>
              </Card>
            );

            if (mergeMode) {
              return (
                <button
                  key={rec.id}
                  type="button"
                  onClick={() => toggleSelect(rec.id)}
                  className="block w-full text-left cursor-pointer"
                  aria-pressed={checked}
                >
                  {cardBody}
                </button>
              );
            }
            return (
              <Link key={rec.id} to={`/records/${rec.id}`} className="block group">
                {cardBody}
              </Link>
            );
          })}
        </div>
      )}

      <Dialog
        open={mergeDialogOpen}
        onOpenChange={(next) => !next && !merging && setMergeDialogOpen(false)}
      >
        <DialogContent className="max-w-lg" showCloseButton={!merging}>
          <DialogHeader>
            <DialogTitle>合并所选记录（{selectedRecords.length} 条）</DialogTitle>
            <DialogDescription>
              所有附件、检验指标、摘要、用药关联将统一合入主记录，原文件全部保留，源记录行将被移除。
            </DialogDescription>
          </DialogHeader>
          {mergeError && (
            <div className="rounded-lg border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm text-destructive">
              {mergeError}
            </div>
          )}
          <div className="space-y-4">
            <div className="space-y-1.5">
              <Label htmlFor="merge-target-record">主记录（保留作为合并目标）</Label>
              <select
                id="merge-target-record"
                value={targetRecordId}
                onChange={(e) => {
                  const nextId = e.target.value;
                  setTargetRecordId(nextId);
                  const chosen = selectedRecords.find((r) => r.id === nextId);
                  if (chosen) {
                    setMergeTitle(chosen.title ?? RECORD_TYPE_LABELS[chosen.type]);
                  }
                }}
                disabled={merging}
                className="h-9 w-full rounded-md border border-input bg-background px-3 text-sm"
              >
                {selectedRecords.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.visit_date ?? "无日期"} · {r.title ?? RECORD_TYPE_LABELS[r.type]}
                    {r.hospital ? `（${r.hospital}）` : ""}
                  </option>
                ))}
              </select>
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="merge-title-input">合并后标题（可选）</Label>
              <Input
                id="merge-title-input"
                value={mergeTitle}
                onChange={(e) => setMergeTitle(e.target.value)}
                disabled={merging}
                placeholder="留空则沿用主记录标题"
              />
            </div>
          </div>
          <DialogFooter>
            <Button variant="outline" disabled={merging} onClick={() => setMergeDialogOpen(false)}>
              取消
            </Button>
            <Button disabled={merging} onClick={() => void handleConfirmMerge()}>
              {merging ? "合并中…" : "确认合并"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
