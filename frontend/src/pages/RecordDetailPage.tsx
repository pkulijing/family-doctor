import {
  ArrowLeft,
  CheckCircle2,
  CheckSquare,
  Download,
  Edit3,
  GitMerge,
  Loader2,
  Plus,
  Sparkles,
  Square,
  Trash2,
  X,
} from "lucide-react";
import { type FormEvent, useCallback, useEffect, useRef, useState } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router-dom";

import { aiApi, indicatorsApi, recordsApi } from "@/api/client";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { ImageLightbox } from "@/components/ImageLightbox";
import { PdfViewer } from "@/components/PdfViewer";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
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
import { Textarea } from "@/components/ui/textarea";
import {
  type AIImportMemberAction,
  type AIParseResult,
  formatConversionHint,
  formatFileSize,
  formatIndicatorValue,
  INDICATOR_CATEGORIES,
  INDICATOR_STATUS_LABELS,
  type Indicator,
  type IndicatorInput,
  type IndicatorStatus,
  isLongIndicatorValue,
  type MedicalRecord,
  type MedicalRecordDetail,
  RECORD_TYPE_LABELS,
  statusBadgeVariant,
} from "@/types";

function parseDateMs(raw: string | null): number | null {
  if (!raw) return null;
  const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(raw.trim());
  if (!match) return null;
  const ts = Date.UTC(Number(match[1]), Number(match[2]) - 1, Number(match[3]));
  return Number.isNaN(ts) ? null : ts;
}

function isLikelyRelatedRecord(base: MedicalRecord, candidate: MedicalRecord): boolean {
  const baseMs = parseDateMs(base.visit_date);
  const candMs = parseDateMs(candidate.visit_date);
  if (baseMs === null || candMs === null) return false;
  const deltaDays = Math.abs(candMs - baseMs) / 86_400_000;
  const hA = (base.hospital ?? "").replace(/[\s()（）\-—·.。]/g, "").toLowerCase();
  const hB = (candidate.hospital ?? "").replace(/[\s()（）\-—·.。]/g, "").toLowerCase();
  const sameHospital = Boolean(
    hA &&
      hB &&
      (hA === hB || (Math.min(hA.length, hB.length) >= 4 && (hA.includes(hB) || hB.includes(hA)))),
  );
  if (sameHospital && deltaDays <= 14) return true;
  return deltaDays <= 7;
}

interface ImportNotice {
  memberAction: AIImportMemberAction;
  memberName: string;
  indicatorCount: number;
  abnormalCount: number;
  mergedIntoExisting?: boolean;
  warnings: string[];
}

function formatImportMemberText(action: AIImportMemberAction, memberName: string): string {
  switch (action) {
    case "matched":
      return `已自动匹配成员「${memberName}」`;
    case "created":
      return `已识别受检者并自动新建成员「${memberName}」`;
    case "fallback_single":
      return `报告未检测到姓名，已默认归档至唯一成员「${memberName}」`;
    default:
      return `已归档至「${memberName}」`;
  }
}

export function RecordDetailPage() {
  const { id } = useParams();
  const location = useLocation();
  const navigate = useNavigate();
  const mountedRef = useRef(true);
  const loadSeqRef = useRef(0);

  const initialNotice =
    (location.state as { importNotice?: ImportNotice } | null)?.importNotice ?? null;
  const initialMergeNotice =
    (location.state as { mergeNotice?: string } | null)?.mergeNotice ?? null;
  const [importNotice, setImportNotice] = useState<ImportNotice | null>(initialNotice);
  const [mergeNotice, setMergeNotice] = useState<string | null>(initialMergeNotice);

  const [record, setRecord] = useState<MedicalRecordDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [deleteOpen, setDeleteOpen] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const [deleting, setDeleting] = useState(false);

  const [activePdfId, setActivePdfId] = useState<string | null>(null);
  const [lightboxOpen, setLightboxOpen] = useState(false);
  const [lightboxIdx, setLightboxIdx] = useState(0);

  // AI 重解析预览
  const [reparsing, setReparsing] = useState(false);
  const [aiPreview, setAiPreview] = useState<AIParseResult | null>(null);
  const [aiApplyError, setAiApplyError] = useState<string | null>(null);
  const [applyingAi, setApplyingAi] = useState(false);

  // 单项指标补录/编辑弹窗
  const [indOpen, setIndOpen] = useState(false);
  const [savingInd, setSavingInd] = useState(false);
  const [indError, setIndError] = useState<string | null>(null);
  const [editingInd, setEditingInd] = useState<Indicator | null>(null);
  const [indName, setIndName] = useState("");
  const [indVal, setIndVal] = useState("");
  const [indUnit, setIndUnit] = useState("");
  const [indRef, setIndRef] = useState("");
  const [indCat, setIndCat] = useState("");
  const [indStatus, setIndStatus] = useState<IndicatorStatus | "">("");

  // 手动合并其他记录到当前记录
  const [mergeOpen, setMergeOpen] = useState(false);
  const [mergeCandidates, setMergeCandidates] = useState<MedicalRecord[]>([]);
  const [mergeLoading, setMergeLoading] = useState(false);
  const [mergeQuery, setMergeQuery] = useState("");
  const [selectedMergeIds, setSelectedMergeIds] = useState<string[]>([]);
  const [merging, setMerging] = useState(false);
  const [mergeError, setMergeError] = useState<string | null>(null);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      loadSeqRef.current += 1;
    };
  }, []);

  const loadRecord = useCallback(
    async ({ silent = false }: { silent?: boolean } = {}) => {
      if (!id) return;
      const seq = loadSeqRef.current + 1;
      loadSeqRef.current = seq;
      if (!silent) setLoading(true);
      setError(null);
      try {
        const detail = await recordsApi.get(id);
        if (!mountedRef.current || loadSeqRef.current !== seq) return;
        setRecord(detail);
        const firstPdf = detail.attachments.find((a) => a.kind === "pdf");
        setActivePdfId((prev) =>
          prev && detail.attachments.some((a) => a.id === prev) ? prev : (firstPdf?.id ?? null),
        );
      } catch (err) {
        if (!mountedRef.current || loadSeqRef.current !== seq) return;
        setError(err instanceof Error ? err.message : "加载记录详情失败");
      } finally {
        if (mountedRef.current && loadSeqRef.current === seq) {
          setLoading(false);
        }
      }
    },
    [id],
  );

  useEffect(() => {
    setRecord(null);
    setActivePdfId(null);
    void loadRecord();
  }, [loadRecord]);

  const handleDelete = async () => {
    if (!id || deleting) return;
    setDeleteError(null);
    try {
      setDeleting(true);
      await recordsApi.delete(id);
      if (!mountedRef.current) return;
      navigate("/records", { replace: true });
    } catch (err) {
      if (mountedRef.current) {
        setDeleteError(err instanceof Error ? err.message : "删除记录失败");
      }
    } finally {
      if (mountedRef.current) setDeleting(false);
    }
  };

  const handleReparse = async () => {
    if (!id || reparsing) return;
    setError(null);
    setAiApplyError(null);
    setReparsing(true);
    try {
      const res = await aiApi.parseRecord(id);
      if (mountedRef.current) setAiPreview(res);
    } catch (err) {
      if (mountedRef.current) {
        setError(err instanceof Error ? err.message : "AI 重新识别失败");
      }
    } finally {
      if (mountedRef.current) setReparsing(false);
    }
  };

  const applyAiPreview = async (mode: "replace" | "merge") => {
    if (!record || !aiPreview || applyingAi) return;
    setAiApplyError(null);
    setApplyingAi(true);
    try {
      const fd = new FormData();
      // 仅在覆盖替换模式下更新记录元数据；追加指标模式只合并指标并完整保留旧指标字段
      if (mode === "replace") {
        if (aiPreview.title) fd.append("title", aiPreview.title);
        if (aiPreview.hospital) fd.append("hospital", aiPreview.hospital);
        if (aiPreview.department) fd.append("department", aiPreview.department);
        if (aiPreview.doctor) fd.append("doctor", aiPreview.doctor);
        if (aiPreview.visit_date) fd.append("visit_date", aiPreview.visit_date);
        if (aiPreview.ai_summary) fd.append("ai_summary", aiPreview.ai_summary);
        if (aiPreview.content) fd.append("content", aiPreview.content);
        if (aiPreview.ocr_raw) fd.append("ocr_raw", aiPreview.ocr_raw);
      }

      const base: IndicatorInput[] =
        mode === "merge"
          ? record.indicators.map((i) => ({
              name: i.name,
              canonical_name: i.canonical_name,
              canonical_code: i.canonical_code,
              code: i.code,
              category: i.category,
              value_type: i.value_type,
              value_num: i.value_num,
              value_text: i.value_text,
              unit: i.unit,
              ref_low: i.ref_low,
              ref_high: i.ref_high,
              ref_range: i.ref_range,
              status: i.status,
              measured_at: i.measured_at,
              notes: i.notes,
              raw_category: i.raw_category,
              raw_name: i.raw_name,
              raw_value_text: i.raw_value_text,
              raw_unit: i.raw_unit,
              raw_ref_range: i.raw_ref_range,
              source_group_id: i.source_group_id,
            }))
          : [];
      const merged = [...base, ...aiPreview.indicators];
      fd.append("indicators_json", JSON.stringify(merged));

      const updated = await recordsApi.update(record.id, fd);
      if (!mountedRef.current) return;
      setRecord(updated);
      setAiPreview(null);
    } catch (err) {
      if (mountedRef.current) {
        setAiApplyError(err instanceof Error ? err.message : "应用 AI 结果失败");
      }
    } finally {
      if (mountedRef.current) setApplyingAi(false);
    }
  };

  const openAddIndicator = () => {
    setEditingInd(null);
    setIndError(null);
    setIndName("");
    setIndVal("");
    setIndUnit("");
    setIndRef("");
    setIndCat("");
    setIndStatus("");
    setIndOpen(true);
  };

  const openEditIndicator = (ind: Indicator) => {
    setEditingInd(ind);
    setIndError(null);
    setIndName(ind.name);
    setIndVal(ind.value_text);
    setIndUnit(ind.unit ?? "");
    setIndRef(ind.ref_range ?? "");
    setIndCat(ind.category);
    setIndStatus(ind.status);
    setIndOpen(true);
  };

  const handleSaveIndicator = async (e: FormEvent) => {
    e.preventDefault();
    if (!record || !indName.trim() || savingInd) return;
    setIndError(null);
    setSavingInd(true);
    try {
      if (editingInd) {
        // 仅提交用户实际修改的字段，避免破坏后端对未改字段（value_num/ref_low/ref_high/status/category）的保留与重算契约
        const patch: Partial<IndicatorInput> = {};
        const nextName = indName.trim();
        const nextVal = indVal.trim();
        const nextUnit = indUnit.trim() || null;
        const nextRef = indRef.trim() || null;
        if (nextName !== editingInd.name) patch.name = nextName;
        if (nextVal !== editingInd.value_text) patch.value_text = nextVal;
        if (nextUnit !== (editingInd.unit ?? null)) patch.unit = nextUnit;
        if (nextRef !== (editingInd.ref_range ?? null)) patch.ref_range = nextRef;
        if (indCat && indCat !== editingInd.category) patch.category = indCat;
        if (indStatus && indStatus !== editingInd.status) patch.status = indStatus;
        if (Object.keys(patch).length > 0) {
          await indicatorsApi.update(editingInd.id, patch);
        }
      } else {
        await indicatorsApi.create({
          record_id: record.id,
          name: indName.trim(),
          value_text: indVal.trim(),
          unit: indUnit.trim() || null,
          ref_range: indRef.trim() || null,
          category: indCat || undefined,
          status: indStatus || undefined,
        });
      }
      if (!mountedRef.current) return;
      setIndOpen(false);
      await loadRecord({ silent: true });
    } catch (err) {
      if (mountedRef.current) {
        setIndError(err instanceof Error ? err.message : "保存指标失败");
      }
    } finally {
      if (mountedRef.current) setSavingInd(false);
    }
  };

  const handleDeleteIndicator = async (indId: string) => {
    setError(null);
    try {
      await indicatorsApi.delete(indId);
      await loadRecord({ silent: true });
    } catch (err) {
      if (mountedRef.current) {
        setError(err instanceof Error ? err.message : "删除指标失败");
      }
    }
  };

  const openMergeModal = async () => {
    if (!record) return;
    setMergeOpen(true);
    setMergeQuery("");
    setSelectedMergeIds([]);
    setMergeError(null);
    setMergeLoading(true);
    try {
      const list = await recordsApi.list({ member_id: record.member_id });
      if (!mountedRef.current) return;
      const others = list.filter((item) => item.id !== record.id);
      others.sort((a, b) => {
        const relA = isLikelyRelatedRecord(record, a) ? 0 : 1;
        const relB = isLikelyRelatedRecord(record, b) ? 0 : 1;
        if (relA !== relB) return relA - relB;
        return (b.visit_date ?? "").localeCompare(a.visit_date ?? "");
      });
      setMergeCandidates(others);
    } catch (err) {
      if (mountedRef.current) {
        setMergeError(err instanceof Error ? err.message : "加载候选记录失败");
      }
    } finally {
      if (mountedRef.current) setMergeLoading(false);
    }
  };

  const toggleMergeCandidate = (candId: string) => {
    setSelectedMergeIds((prev) =>
      prev.includes(candId) ? prev.filter((item) => item !== candId) : [...prev, candId],
    );
  };

  const handleConfirmDetailMerge = async () => {
    if (!record || selectedMergeIds.length === 0 || merging) return;
    setMergeError(null);
    setMerging(true);
    try {
      const count = selectedMergeIds.length;
      const updated = await recordsApi.merge({
        target_record_id: record.id,
        source_record_ids: selectedMergeIds,
      });
      if (!mountedRef.current) return;
      setRecord(updated);
      const firstPdf = updated.attachments.find((a) => a.kind === "pdf");
      setActivePdfId((prev) =>
        prev && updated.attachments.some((a) => a.id === prev) ? prev : (firstPdf?.id ?? null),
      );
      setMergeOpen(false);
      setMergeNotice(`已将 ${count} 条关联记录合并到当前记录。`);
    } catch (err) {
      if (mountedRef.current) {
        setMergeError(err instanceof Error ? err.message : "合并记录失败");
      }
    } finally {
      if (mountedRef.current) setMerging(false);
    }
  };

  if (loading) {
    return <div className="h-72 rounded-xl bg-muted animate-pulse" />;
  }
  if (!record) {
    return (
      <div className="text-center py-12 space-y-3">
        <p className="text-sm text-muted-foreground">{error ?? "记录不存在"}</p>
        <Button variant="outline" onClick={() => navigate("/records")}>
          返回记录列表
        </Button>
      </div>
    );
  }

  const pdfs = record.attachments.filter((a) => a.kind === "pdf");
  const images = record.attachments.filter((a) => a.kind === "image");
  const activePdf = pdfs.find((p) => p.id === activePdfId) ?? pdfs[0] ?? null;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2 min-w-0 flex-1">
          <Button variant="ghost" size="icon" onClick={() => navigate(-1)} aria-label="返回">
            <ArrowLeft className="size-4" />
          </Button>
          <h1 className="text-xl font-bold truncate">
            {record.title ?? RECORD_TYPE_LABELS[record.type]}
          </h1>
          <Badge variant="secondary">{RECORD_TYPE_LABELS[record.type]}</Badge>
        </div>
        <div className="flex flex-wrap gap-2">
          {record.attachments.length > 0 && (
            <Button
              variant="secondary"
              size="sm"
              onClick={() => void handleReparse()}
              disabled={reparsing}
            >
              {reparsing ? (
                <Loader2 className="size-4 animate-spin" />
              ) : (
                <Sparkles className="size-4" />
              )}
              AI 重新识别
            </Button>
          )}
          <Button variant="outline" size="sm" onClick={() => void openMergeModal()}>
            <GitMerge className="size-4" />
            合并记录
          </Button>
          <Button
            variant="outline"
            size="sm"
            onClick={() => navigate(`/records/${record.id}/edit`)}
          >
            <Edit3 className="size-4" />
            编辑
          </Button>
          <Button
            variant="destructive"
            size="sm"
            onClick={() => {
              setDeleteError(null);
              setDeleteOpen(true);
            }}
          >
            <Trash2 className="size-4" />
            删除
          </Button>
        </div>
      </div>

      {mergeNotice && (
        <div className="rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-4 py-3 text-sm text-emerald-700 dark:text-emerald-300 flex items-center justify-between gap-3">
          <div className="flex items-center gap-1.5 min-w-0">
            <CheckCircle2 className="size-4 shrink-0" />
            <span className="truncate">{mergeNotice}</span>
          </div>
          <Button
            variant="ghost"
            size="icon"
            className="size-7 shrink-0 text-current hover:bg-emerald-500/20"
            aria-label="关闭合并提示"
            onClick={() => setMergeNotice(null)}
          >
            <X className="size-4" />
          </Button>
        </div>
      )}

      {importNotice && (
        <div className="rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-4 py-3 text-sm text-emerald-700 dark:text-emerald-300 flex items-start justify-between gap-3">
          <div className="space-y-1 min-w-0">
            <div className="font-medium flex items-center gap-1.5">
              <CheckCircle2 className="size-4 shrink-0" />
              <span>
                AI 自动识别入库成功：
                {formatImportMemberText(importNotice.memberAction, importNotice.memberName)}
              </span>
            </div>
            <div className="text-xs opacity-90">
              {importNotice.mergedIntoExisting ? "已自动合并至关联就诊记录；" : ""}
              共提取 {importNotice.indicatorCount} 项指标
              {importNotice.abnormalCount > 0 ? `（${importNotice.abnormalCount} 项异常）` : ""}
              ，如有需要可点击右上角「编辑」或「补录指标」微调。
            </div>
            {importNotice.warnings.map((w) => (
              <div key={w} className="text-xs text-amber-600 dark:text-amber-300">
                • {w}
              </div>
            ))}
          </div>
          <Button
            variant="ghost"
            size="icon"
            className="size-7 shrink-0 text-current hover:bg-emerald-500/20"
            aria-label="关闭入库提示"
            onClick={() => setImportNotice(null)}
          >
            <X className="size-4" />
          </Button>
        </div>
      )}

      {error && (
        <div className="rounded-lg border border-destructive/40 bg-destructive/10 px-4 py-3 text-sm text-destructive">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
        {/* 左栏：元数据 + 摘要 + 正文 + 指标表 */}
        <div
          className={
            record.attachments.length > 0 ? "lg:col-span-6 space-y-4" : "lg:col-span-12 space-y-4"
          }
        >
          <Card>
            <CardContent className="grid grid-cols-2 sm:grid-cols-3 gap-3 text-sm">
              <div className="min-w-0 break-words">
                <div className="text-xs text-muted-foreground">家庭成员</div>
                <Link
                  to={`/members/${record.member_id}`}
                  className="font-medium text-primary hover:underline"
                >
                  {record.member_name}
                </Link>
              </div>
              <div className="min-w-0 break-words">
                <div className="text-xs text-muted-foreground">日期</div>
                <div className="font-medium">{record.visit_date ?? "未填写"}</div>
              </div>
              <div className="min-w-0 break-words">
                <div className="text-xs text-muted-foreground">医院</div>
                <div className="font-medium">{record.hospital ?? "未填写"}</div>
              </div>
              <div className="min-w-0 break-words">
                <div className="text-xs text-muted-foreground">科室</div>
                <div className="font-medium">{record.department ?? "未填写"}</div>
              </div>
              <div className="min-w-0 break-words">
                <div className="text-xs text-muted-foreground">医生</div>
                <div className="font-medium">{record.doctor ?? "未填写"}</div>
              </div>
              <div className="min-w-0 break-words">
                <div className="text-xs text-muted-foreground">异常指标</div>
                <div className="font-medium">{record.abnormal_count} 项</div>
              </div>
            </CardContent>
          </Card>

          {record.ai_summary && (
            <Card className="border-primary/30 bg-primary/5">
              <CardHeader className="pb-1">
                <CardTitle className="text-sm flex items-center gap-1.5">
                  <Sparkles className="size-4 text-primary" />
                  AI 重点摘要
                </CardTitle>
              </CardHeader>
              <CardContent className="text-sm whitespace-pre-wrap leading-relaxed">
                {record.ai_summary}
              </CardContent>
            </Card>
          )}

          {record.content && (
            <Card>
              <CardHeader className="pb-1">
                <CardTitle className="text-sm">详细内容</CardTitle>
              </CardHeader>
              <CardContent className="text-sm whitespace-pre-wrap leading-relaxed text-muted-foreground">
                {record.content}
              </CardContent>
            </Card>
          )}

          {record.tags.length > 0 && (
            <div className="flex flex-wrap gap-1.5">
              {record.tags.map((tag) => (
                <Badge key={tag} variant="outline">
                  #{tag}
                </Badge>
              ))}
            </div>
          )}

          {/* 结构化指标表 */}
          <Card>
            <CardHeader className="pb-2 flex-row items-center justify-between space-y-0">
              <CardTitle className="text-base">
                结构化指标（{record.indicators.length} 项）
              </CardTitle>
              <Button variant="outline" size="sm" onClick={openAddIndicator}>
                <Plus className="size-4" />
                补录指标
              </Button>
            </CardHeader>
            <CardContent>
              {record.indicators.length === 0 ? (
                <p className="text-sm text-muted-foreground text-center py-6">暂无结构化指标</p>
              ) : (
                <div className="divide-y">
                  {record.indicators.map((ind) => {
                    const valueDisplay = formatIndicatorValue(ind.value_text, ind.unit);
                    const isLong = isLongIndicatorValue(ind.value_text, ind.unit);
                    const convHint = formatConversionHint(ind);
                    const actionButtons = (
                      <>
                        <Badge variant={statusBadgeVariant(ind.status)} className="shrink-0">
                          {INDICATOR_STATUS_LABELS[ind.status]}
                        </Badge>
                        <Button
                          variant="ghost"
                          size="icon"
                          className="size-7"
                          aria-label={`编辑指标 ${ind.name}`}
                          onClick={() => openEditIndicator(ind)}
                        >
                          <Edit3 className="size-3.5" />
                        </Button>
                        <Button
                          variant="ghost"
                          size="icon"
                          className="size-7 text-muted-foreground hover:text-destructive"
                          aria-label={`删除指标 ${ind.name}`}
                          onClick={() => void handleDeleteIndicator(ind.id)}
                        >
                          <Trash2 className="size-3.5" />
                        </Button>
                      </>
                    );

                    if (isLong) {
                      return (
                        <div key={ind.id} className="py-2.5 space-y-1.5 text-sm min-w-0">
                          <div className="flex items-start justify-between gap-2 min-w-0">
                            <div className="min-w-0 flex-1">
                              <Link
                                to={`/indicators?member_id=${encodeURIComponent(ind.member_id)}&name=${encodeURIComponent(ind.canonical_name)}`}
                                className="font-medium hover:text-primary hover:underline truncate block"
                              >
                                {ind.canonical_name}
                              </Link>
                              <div className="text-xs text-muted-foreground break-words">
                                {ind.category}
                                {ind.ref_range ? ` · 参考 ${ind.ref_range}` : ""}
                              </div>
                            </div>
                            <div className="flex items-center gap-1 shrink-0">{actionButtons}</div>
                          </div>
                          <div className="rounded-md bg-muted/40 px-2.5 py-1.5 text-sm leading-relaxed break-words whitespace-pre-wrap text-foreground">
                            {valueDisplay}
                          </div>
                        </div>
                      );
                    }

                    return (
                      <div
                        key={ind.id}
                        className="py-2.5 flex items-center justify-between gap-2 text-sm min-w-0"
                      >
                        <div className="min-w-0 flex-1">
                          <Link
                            to={`/indicators?member_id=${encodeURIComponent(ind.member_id)}&name=${encodeURIComponent(ind.canonical_name)}`}
                            className="font-medium hover:text-primary hover:underline truncate block"
                          >
                            {ind.canonical_name}
                          </Link>
                          <div className="text-xs text-muted-foreground truncate">
                            {ind.category}
                            {ind.ref_range ? ` · 参考 ${ind.ref_range}` : ""}
                            {convHint ? ` · ${convHint}` : ""}
                            {ind.raw_name && ind.raw_name !== ind.canonical_name
                              ? ` · 原项 ${ind.raw_name}`
                              : ""}
                          </div>
                        </div>
                        <div className="flex items-center gap-1.5 shrink-0">
                          <span className="font-semibold">{valueDisplay}</span>
                          {actionButtons}
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </CardContent>
          </Card>
        </div>

        {/* 右栏：PDF 与单据图片预览 */}
        {record.attachments.length > 0 && (
          <div className="lg:col-span-6 lg:sticky lg:top-6 space-y-4">
            {pdfs.length > 0 && (
              <div className="space-y-2">
                {pdfs.length > 1 && (
                  <div className="flex flex-wrap gap-1.5">
                    {pdfs.map((p) => (
                      <Button
                        key={p.id}
                        variant={activePdf?.id === p.id ? "default" : "outline"}
                        size="sm"
                        onClick={() => setActivePdfId(p.id)}
                      >
                        {p.original_name}
                      </Button>
                    ))}
                  </div>
                )}
                {activePdf && <PdfViewer url={activePdf.url} fileName={activePdf.original_name} />}
              </div>
            )}

            {images.length > 0 && (
              <Card>
                <CardHeader className="pb-2">
                  <CardTitle className="text-sm">单据图片（{images.length} 张）</CardTitle>
                </CardHeader>
                <CardContent className="grid grid-cols-2 sm:grid-cols-3 gap-2.5">
                  {images.map((img, idx) => (
                    <div key={img.id} className="group relative rounded-lg overflow-hidden border">
                      <button
                        type="button"
                        onClick={() => {
                          setLightboxIdx(idx);
                          setLightboxOpen(true);
                        }}
                        className="block w-full aspect-square cursor-pointer"
                      >
                        <img
                          src={img.url}
                          alt={img.original_name}
                          className="w-full h-full object-cover group-hover:scale-105 transition-transform"
                        />
                      </button>
                      <a
                        href={img.url}
                        download={img.original_name}
                        aria-label={`下载 ${img.original_name}`}
                        className="absolute bottom-1.5 right-1.5 rounded bg-black/65 p-1 text-white opacity-80 hover:opacity-100"
                      >
                        <Download className="size-3.5" />
                      </a>
                    </div>
                  ))}
                </CardContent>
              </Card>
            )}

            <div className="text-xs text-muted-foreground space-y-1">
              {record.attachments.map((att) => (
                <div key={att.id} className="flex items-center justify-between gap-2">
                  <span className="truncate">{att.original_name}</span>
                  <span>{formatFileSize(att.size)}</span>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>

      <ImageLightbox
        images={images.map((i) => ({ url: i.url, name: i.original_name }))}
        index={lightboxIdx}
        open={lightboxOpen}
        onClose={() => setLightboxOpen(false)}
        onChangeIndex={setLightboxIdx}
      />

      <ConfirmDialog
        open={deleteOpen}
        title="删除医疗记录"
        description="确定要删除这条记录吗？关联的体检指标和磁盘附件原文件也会一并删除且不可恢复。"
        error={deleteError}
        confirmLabel="确认删除"
        destructive
        loading={deleting}
        onCancel={() => setDeleteOpen(false)}
        onConfirm={() => void handleDelete()}
      />

      {/* AI 重新识别确认弹窗 */}
      <Dialog
        open={aiPreview !== null}
        onOpenChange={(next) => !next && !applyingAi && setAiPreview(null)}
      >
        <DialogContent className="max-w-xl" showCloseButton={!applyingAi}>
          <DialogHeader>
            <DialogTitle>AI 重新识别结果预览</DialogTitle>
          </DialogHeader>
          {aiApplyError && (
            <div className="rounded-lg border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm text-destructive">
              {aiApplyError}
            </div>
          )}
          {aiPreview && (
            <div className="space-y-3 text-sm">
              <div className="rounded-lg bg-muted/40 p-3 space-y-1">
                <div>标题：{aiPreview.title ?? "-"}</div>
                <div>医院：{aiPreview.hospital ?? "-"}</div>
                <div>日期：{aiPreview.visit_date ?? "-"}</div>
                <div>提取指标：{aiPreview.indicators.length} 项</div>
              </div>
              {aiPreview.ai_summary && (
                <p className="text-muted-foreground">{aiPreview.ai_summary}</p>
              )}
              {aiPreview.warnings.map((w) => (
                <p key={w} className="text-xs text-amber-500">
                  • {w}
                </p>
              ))}
              <p className="text-xs text-muted-foreground">
                「追加指标」仅合并新识别指标并保留当前记录信息与旧指标；「覆盖替换」会用本次识别结果更新记录信息与指标列表。
              </p>
            </div>
          )}
          <DialogFooter>
            <Button variant="outline" disabled={applyingAi} onClick={() => setAiPreview(null)}>
              取消
            </Button>
            <Button
              variant="secondary"
              disabled={applyingAi}
              onClick={() => void applyAiPreview("merge")}
            >
              {applyingAi ? "应用中…" : "追加指标"}
            </Button>
            <Button disabled={applyingAi} onClick={() => void applyAiPreview("replace")}>
              {applyingAi ? "应用中…" : "覆盖替换"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* 单项指标补录/编辑弹窗 */}
      <Dialog open={indOpen} onOpenChange={(next) => !next && !savingInd && setIndOpen(false)}>
        <DialogContent showCloseButton={!savingInd}>
          <DialogHeader>
            <DialogTitle>{editingInd ? "编辑指标" : "补录指标"}</DialogTitle>
          </DialogHeader>
          <form onSubmit={(e) => void handleSaveIndicator(e)} className="space-y-3">
            {indError && (
              <div className="rounded-lg border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm text-destructive">
                {indError}
              </div>
            )}
            <div className="space-y-1">
              <Label htmlFor="quick-ind-name">指标名</Label>
              <Input
                id="quick-ind-name"
                value={indName}
                onChange={(e) => setIndName(e.target.value)}
                required
              />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div className="space-y-1">
                <Label htmlFor="quick-ind-val">结果值</Label>
                {indVal.length > 24 || indVal.includes("\n") ? (
                  <Textarea
                    id="quick-ind-val"
                    rows={3}
                    value={indVal}
                    onChange={(e) => setIndVal(e.target.value)}
                    required
                  />
                ) : (
                  <Input
                    id="quick-ind-val"
                    value={indVal}
                    onChange={(e) => setIndVal(e.target.value)}
                    required
                  />
                )}
              </div>
              <div className="space-y-1">
                <Label htmlFor="quick-ind-unit">单位</Label>
                <Input
                  id="quick-ind-unit"
                  value={indUnit}
                  onChange={(e) => setIndUnit(e.target.value)}
                />
              </div>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div className="space-y-1">
                <Label htmlFor="quick-ind-ref">参考范围</Label>
                <Input
                  id="quick-ind-ref"
                  value={indRef}
                  onChange={(e) => setIndRef(e.target.value)}
                />
              </div>
              <div className="space-y-1">
                <Label htmlFor="quick-ind-cat">大类</Label>
                <select
                  id="quick-ind-cat"
                  value={indCat}
                  onChange={(e) => setIndCat(e.target.value)}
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
            </div>
            <div className="space-y-1">
              <Label htmlFor="quick-ind-status">状态</Label>
              <select
                id="quick-ind-status"
                value={indStatus}
                onChange={(e) => setIndStatus(e.target.value as IndicatorStatus | "")}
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
            <DialogFooter>
              <Button variant="outline" disabled={savingInd} onClick={() => setIndOpen(false)}>
                取消
              </Button>
              <Button type="submit" disabled={savingInd}>
                {savingInd ? "保存中…" : "保存"}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      {/* 合并其他记录到当前记录弹窗 */}
      <Dialog open={mergeOpen} onOpenChange={(next) => !next && !merging && setMergeOpen(false)}>
        <DialogContent className="max-w-xl max-h-[85vh] overflow-y-auto" showCloseButton={!merging}>
          <DialogHeader>
            <DialogTitle>合并其他记录到当前记录</DialogTitle>
            <DialogDescription>
              已将同院 14 天内或 7
              天内的记录标为「疑似关联」并置顶；合并后附件、指标与用药将全部保留。
            </DialogDescription>
          </DialogHeader>
          {mergeError && (
            <div className="rounded-lg border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm text-destructive">
              {mergeError}
            </div>
          )}
          <Input
            placeholder="筛选标题、医院或科室…"
            value={mergeQuery}
            onChange={(e) => setMergeQuery(e.target.value)}
            disabled={mergeLoading || merging}
          />
          {mergeLoading ? (
            <div className="py-8 flex items-center justify-center gap-2 text-sm text-muted-foreground">
              <Loader2 className="size-4 animate-spin" />
              正在加载同成员记录…
            </div>
          ) : (
            <div className="space-y-2 max-h-[45vh] overflow-y-auto pr-1">
              {(() => {
                const kw = mergeQuery.trim().toLowerCase();
                const filtered = mergeCandidates.filter((cand) => {
                  if (!kw) return true;
                  return (
                    (cand.title ?? "").toLowerCase().includes(kw) ||
                    (cand.hospital ?? "").toLowerCase().includes(kw) ||
                    (cand.department ?? "").toLowerCase().includes(kw) ||
                    (cand.visit_date ?? "").toLowerCase().includes(kw)
                  );
                });
                if (filtered.length === 0) {
                  return (
                    <div className="py-8 text-center text-sm text-muted-foreground">
                      暂无可合并的其他记录
                    </div>
                  );
                }
                return filtered.map((cand) => {
                  const checked = selectedMergeIds.includes(cand.id);
                  const likely = isLikelyRelatedRecord(record, cand);
                  return (
                    <button
                      key={cand.id}
                      type="button"
                      onClick={() => toggleMergeCandidate(cand.id)}
                      className={`w-full rounded-lg border p-3 text-left flex items-start gap-2.5 transition-colors cursor-pointer ${
                        checked ? "border-primary bg-primary/5" : "hover:bg-accent/50"
                      }`}
                    >
                      <div className="mt-0.5 shrink-0 text-primary">
                        {checked ? (
                          <CheckSquare className="size-4" />
                        ) : (
                          <Square className="size-4 text-muted-foreground" />
                        )}
                      </div>
                      <div className="min-w-0 flex-1 space-y-1">
                        <div className="flex items-center gap-2 flex-wrap">
                          <span className="font-medium text-sm truncate">
                            {cand.title ?? RECORD_TYPE_LABELS[cand.type]}
                          </span>
                          {likely && <Badge variant="info">疑似关联</Badge>}
                          <Badge variant="secondary">{RECORD_TYPE_LABELS[cand.type]}</Badge>
                        </div>
                        <div className="text-xs text-muted-foreground flex flex-wrap gap-x-2">
                          {cand.visit_date && <span>{cand.visit_date}</span>}
                          {cand.hospital && <span>· {cand.hospital}</span>}
                          {cand.department && <span>· {cand.department}</span>}
                          {cand.attachments.length > 0 && (
                            <span>· {cand.attachments.length} 个附件</span>
                          )}
                        </div>
                      </div>
                    </button>
                  );
                });
              })()}
            </div>
          )}
          <DialogFooter>
            <Button variant="outline" disabled={merging} onClick={() => setMergeOpen(false)}>
              取消
            </Button>
            <Button
              disabled={merging || selectedMergeIds.length === 0}
              onClick={() => void handleConfirmDetailMerge()}
            >
              {merging ? "合并中…" : `合并到当前记录（${selectedMergeIds.length} 条）`}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
