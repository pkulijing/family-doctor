import {
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  ExternalLink,
  FileText,
  Layers,
  Loader2,
  RotateCcw,
  Sparkles,
  Trash2,
  Upload,
  UserPlus,
  XCircle,
} from "lucide-react";
import {
  type DragEvent,
  type FormEvent,
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import { aiApi, healthApi, membersApi } from "@/api/client";
import { ImageLightbox } from "@/components/ImageLightbox";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { cn } from "@/lib/utils";
import {
  formatFileSize,
  type ImportBatchDetail,
  type ImportBatchSummary,
  type ImportTask,
  type Member,
  RECORD_TYPE_LABELS,
} from "@/types";

const UPLOAD_CHUNK_SIZE = 3;
const POLL_INTERVAL_MS = 2500;
const MAX_SIZE_BYTES = 50 * 1024 * 1024;

function taskStatusLabel(status: ImportTask["status"]): string {
  switch (status) {
    case "pending":
      return "排队中";
    case "processing":
      return "识别中";
    case "completed":
      return "已入库";
    case "needs_member":
      return "待指派";
    case "failed":
      return "失败";
  }
}

export function BatchImportPage() {
  const { batchId } = useParams();
  const navigate = useNavigate();
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const mountedRef = useRef(true);

  const [members, setMembers] = useState<Member[]>([]);
  const [aiConfigured, setAiConfigured] = useState<boolean | null>(null);
  const [batches, setBatches] = useState<ImportBatchSummary[]>([]);
  const [activeBatch, setActiveBatch] = useState<ImportBatchDetail | null>(null);

  const [mergeSameVisit, setMergeSameVisit] = useState(true);
  const [explicitMemberId, setExplicitMemberId] = useState("");
  const [dragging, setDragging] = useState(false);

  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [uploadProgress, setUploadProgress] = useState<{ done: number; total: number } | null>(
    null,
  );
  const [rejectedFiles, setRejectedFiles] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [actionBusyKey, setActionBusyKey] = useState<string | null>(null);
  const [newNames, setNewNames] = useState<Record<string, string>>({});

  const [lightboxOpen, setLightboxOpen] = useState(false);
  const [lightboxImages, setLightboxImages] = useState<{ url: string; name: string }[]>([]);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  const refreshBatches = useCallback(async () => {
    const list = await aiApi.listBatches(20);
    if (mountedRef.current) setBatches(list);
    return list;
  }, []);

  const loadBatchDetail = useCallback(async (id: string) => {
    const detail = await aiApi.getBatch(id);
    if (!mountedRef.current) return null;
    setActiveBatch(detail);
    setBatches((prev) => {
      const { tasks: _tasks, ...summary } = detail;
      const idx = prev.findIndex((b) => b.id === summary.id);
      if (idx === -1) return [summary, ...prev];
      const next = [...prev];
      next[idx] = summary;
      return next;
    });
    return detail;
  }, []);

  useEffect(() => {
    let active = true;
    async function init() {
      setLoading(true);
      setError(null);
      try {
        const [mList, health, bList] = await Promise.all([
          membersApi.list(),
          healthApi.get().catch(() => null),
          aiApi.listBatches(20),
        ]);
        if (!active) return;
        setMembers(mList);
        if (health !== null) setAiConfigured(health.ai_configured);
        setBatches(bList);

        const targetId = batchId ?? bList[0]?.id ?? null;
        if (targetId) {
          const detail = await aiApi.getBatch(targetId).catch(() => null);
          if (active) setActiveBatch(detail);
        } else {
          setActiveBatch(null);
        }
      } catch (err) {
        if (active) setError(err instanceof Error ? err.message : "加载批量导入队列失败");
      } finally {
        if (active) setLoading(false);
      }
    }
    void init();
    return () => {
      active = false;
    };
  }, [batchId]);

  const hasInFlightTasks = Boolean(
    activeBatch && activeBatch.pending_count + activeBatch.processing_count > 0,
  );

  useEffect(() => {
    if (!activeBatch?.id || !hasInFlightTasks) return;
    const id = activeBatch.id;
    const timer = window.setInterval(() => {
      void loadBatchDetail(id).catch(() => {
        // 轮询偶发失败不打断用户当前操作，下次周期继续重试
      });
    }, POLL_INTERVAL_MS);
    return () => {
      window.clearInterval(timer);
    };
  }, [activeBatch?.id, hasInFlightTasks, loadBatchDetail]);

  const handleFilesSelected = async (fileList: FileList | File[]) => {
    if (uploading || aiConfigured === false) return;
    const raw = Array.from(fileList);
    if (raw.length === 0) return;

    const valid: File[] = [];
    const localRejected: string[] = [];
    for (const file of raw) {
      if (file.size > MAX_SIZE_BYTES) {
        localRejected.push(`${file.name}：超过 50MB 限制`);
        continue;
      }
      if (!/\.(pdf|png|jpe?g|webp|gif)$/i.test(file.name)) {
        localRejected.push(`${file.name}：格式不支持（仅图片与 PDF）`);
        continue;
      }
      valid.push(file);
    }

    setRejectedFiles(localRejected);
    setError(null);
    if (valid.length === 0) return;

    setUploading(true);
    setUploadProgress({ done: 0, total: valid.length });
    const serverRejected: string[] = [];
    try {
      const created = await aiApi.createBatch({
        merge_same_visit: mergeSameVisit,
        member_id: explicitMemberId || null,
      });
      if (!mountedRef.current) return;
      navigate(`/records/batch/${created.id}`, { replace: true });

      let done = 0;
      for (let i = 0; i < valid.length; i += UPLOAD_CHUNK_SIZE) {
        const chunk = valid.slice(i, i + UPLOAD_CHUNK_SIZE);
        const res = await aiApi.uploadBatchFiles(created.id, chunk);
        if (!mountedRef.current) return;
        serverRejected.push(...res.rejected);
        done += chunk.length;
        setUploadProgress({ done: Math.min(done, valid.length), total: valid.length });
        await loadBatchDetail(created.id);
      }

      if (serverRejected.length > 0 && mountedRef.current) {
        setRejectedFiles((prev) => [...prev, ...serverRejected]);
      }
      await refreshBatches();
    } catch (err) {
      if (mountedRef.current) {
        setError(err instanceof Error ? err.message : "批量上传失败");
      }
    } finally {
      if (mountedRef.current) {
        setUploading(false);
        setUploadProgress(null);
      }
    }
  };

  const handleDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setDragging(false);
    if (e.dataTransfer.files.length > 0) {
      void handleFilesSelected(e.dataTransfer.files);
    }
  };

  const handleAssignExisting = async (task: ImportTask, targetMemberId: string) => {
    if (!activeBatch || actionBusyKey) return;
    setError(null);
    setActionBusyKey(`assign-${task.id}`);
    try {
      const res = await aiApi.assignTaskMember(activeBatch.id, task.id, {
        member_id: targetMemberId,
        apply_to_same_name: false,
      });
      if (mountedRef.current) {
        setActiveBatch(res.batch);
        void refreshBatches();
      }
    } catch (err) {
      if (mountedRef.current) {
        setError(err instanceof Error ? err.message : "指派成员失败");
      }
    } finally {
      if (mountedRef.current) setActionBusyKey(null);
    }
  };

  const handleCreateAndAssign = async (
    task: ImportTask,
    nameRaw: string,
    applyToSameName: boolean,
  ) => {
    const cleanName = nameRaw.trim();
    if (!activeBatch || !cleanName || actionBusyKey) return;
    setError(null);
    setActionBusyKey(applyToSameName ? `group-${cleanName}` : `create-${task.id}`);
    try {
      const res = await aiApi.assignTaskMember(activeBatch.id, task.id, {
        new_member_name: cleanName,
        new_member_gender: task.patient_gender ?? null,
        apply_to_same_name: applyToSameName,
      });
      if (!mountedRef.current) return;
      setActiveBatch(res.batch);
      const [mList] = await Promise.all([membersApi.list(), refreshBatches()]);
      if (mountedRef.current) setMembers(mList);
    } catch (err) {
      if (mountedRef.current) {
        setError(err instanceof Error ? err.message : "新建成员并归档失败");
      }
    } finally {
      if (mountedRef.current) setActionBusyKey(null);
    }
  };

  const handleRetryTask = async (taskId: string) => {
    if (!activeBatch || actionBusyKey) return;
    setError(null);
    setActionBusyKey(`retry-${taskId}`);
    try {
      const updated = await aiApi.retryTask(activeBatch.id, taskId);
      if (mountedRef.current) {
        setActiveBatch(updated);
        void refreshBatches();
      }
    } catch (err) {
      if (mountedRef.current) {
        setError(err instanceof Error ? err.message : "重试任务失败");
      }
    } finally {
      if (mountedRef.current) setActionBusyKey(null);
    }
  };

  const handleRetryAllFailed = async () => {
    if (!activeBatch || actionBusyKey) return;
    setError(null);
    setActionBusyKey("retry-all");
    try {
      const updated = await aiApi.retryFailedTasks(activeBatch.id);
      if (mountedRef.current) {
        setActiveBatch(updated);
        void refreshBatches();
      }
    } catch (err) {
      if (mountedRef.current) {
        setError(err instanceof Error ? err.message : "重试失败项出错");
      }
    } finally {
      if (mountedRef.current) setActionBusyKey(null);
    }
  };

  const handleDeleteTask = async (taskId: string) => {
    if (!activeBatch || actionBusyKey) return;
    setError(null);
    setActionBusyKey(`del-${taskId}`);
    try {
      const updated = await aiApi.deleteTask(activeBatch.id, taskId);
      if (mountedRef.current) {
        setActiveBatch(updated);
        void refreshBatches();
      }
    } catch (err) {
      if (mountedRef.current) {
        setError(err instanceof Error ? err.message : "删除任务失败");
      }
    } finally {
      if (mountedRef.current) setActionBusyKey(null);
    }
  };

  const handleDeleteBatch = async (id: string) => {
    if (actionBusyKey) return;
    setError(null);
    setActionBusyKey(`del-batch-${id}`);
    try {
      await aiApi.deleteBatch(id);
      if (!mountedRef.current) return;
      const remaining = await refreshBatches();
      if (activeBatch?.id === id) {
        const nextId = remaining[0]?.id;
        if (nextId) {
          navigate(`/records/batch/${nextId}`, { replace: true });
        } else {
          setActiveBatch(null);
          navigate("/records/batch", { replace: true });
        }
      }
    } catch (err) {
      if (mountedRef.current) {
        setError(err instanceof Error ? err.message : "删除批次失败");
      }
    } finally {
      if (mountedRef.current) setActionBusyKey(null);
    }
  };

  const groupedTasks = useMemo(() => {
    const tasks = activeBatch?.tasks ?? [];
    const needsMember = tasks.filter((t) => t.status === "needs_member");
    const failed = tasks.filter((t) => t.status === "failed");
    const active = tasks.filter((t) => t.status === "processing" || t.status === "pending");
    const completed = tasks.filter((t) => t.status === "completed");

    const sameNameGroups = new Map<string, ImportTask[]>();
    for (const task of needsMember) {
      const name = task.patient_name?.trim();
      if (!name) continue;
      const existing = sameNameGroups.get(name) ?? [];
      existing.push(task);
      sameNameGroups.set(name, existing);
    }
    const bulkNameGroups = Array.from(sameNameGroups.entries()).filter(
      ([, list]) => list.length >= 2,
    );

    return { needsMember, failed, active, completed, bulkNameGroups };
  }, [activeBatch]);

  const progressPct = useMemo(() => {
    if (!activeBatch || activeBatch.total_count === 0) return 0;
    const finished =
      activeBatch.completed_count + activeBatch.needs_member_count + activeBatch.failed_count;
    return Math.round((finished / activeBatch.total_count) * 100);
  }, [activeBatch]);

  const openTaskPreview = (task: ImportTask) => {
    if (task.attachment.kind === "pdf") {
      window.open(task.attachment.url, "_blank", "noreferrer");
      return;
    }
    setLightboxImages([{ url: task.attachment.url, name: task.original_name }]);
    setLightboxOpen(true);
  };

  if (loading) {
    return <div className="h-80 rounded-xl bg-muted animate-pulse" />;
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2 min-w-0">
          <Button
            variant="ghost"
            size="icon"
            onClick={() => navigate("/records")}
            aria-label="返回"
          >
            <ArrowLeft className="size-4" />
          </Button>
          <div className="min-w-0">
            <h1 className="text-xl font-bold truncate">批量导入历史单据</h1>
            <p className="text-xs text-muted-foreground mt-0.5">
              一次选中多张病历、处方、化验单或发票照片，后台自动 AI 识别并合并同日同院就诊记录
            </p>
          </div>
        </div>
        <Button variant="outline" size="sm" asChild>
          <Link to="/records/add">单份快速上传</Link>
        </Button>
      </div>

      {aiConfigured === false && (
        <div className="rounded-lg border border-amber-500/40 bg-amber-500/10 px-4 py-3 text-sm flex flex-wrap items-center justify-between gap-2">
          <span>尚未配置 AI 接口，前往系统设置配置后即可批量识别历史单据。</span>
          <Button size="sm" asChild>
            <Link to="/settings">前往系统设置</Link>
          </Button>
        </div>
      )}

      {error && (
        <div className="rounded-lg border border-destructive/40 bg-destructive/10 px-4 py-3 text-sm text-destructive">
          {error}
        </div>
      )}

      {rejectedFiles.length > 0 && (
        <div className="rounded-lg border border-amber-500/40 bg-amber-500/10 px-4 py-3 text-sm space-y-1">
          <div className="font-medium text-amber-700 dark:text-amber-300">
            以下 {rejectedFiles.length} 个文件未入队：
          </div>
          {rejectedFiles.map((msg) => (
            <div key={msg} className="text-xs text-muted-foreground break-words">
              • {msg}
            </div>
          ))}
        </div>
      )}

      {/* 批量上传卡片 */}
      <Card>
        <CardHeader className="pb-2">
          <CardTitle className="text-base">上传一批照片 / PDF</CardTitle>
          <CardDescription>
            系统严格按姓名匹配已有成员；未建档姓名或未拍到姓名的单据会标为「待指派」，不会阻塞整批队列，也不易误建重名成员。
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <div className="flex items-center gap-2">
              <Switch
                id="batch-merge-same-visit"
                checked={mergeSameVisit}
                onCheckedChange={setMergeSameVisit}
                disabled={uploading}
              />
              <Label htmlFor="batch-merge-same-visit" className="text-sm">
                智能合并同次就诊（同院 ±2 天自动合并，同院同科室/检查报告 ±7 天自动合并）
              </Label>
            </div>
            <div className="flex items-center gap-2 shrink-0">
              <Label htmlFor="batch-member-override" className="text-xs text-muted-foreground">
                归属成员
              </Label>
              <select
                id="batch-member-override"
                value={explicitMemberId}
                onChange={(e) => setExplicitMemberId(e.target.value)}
                disabled={uploading}
                className="h-9 rounded-md border border-input bg-background px-2.5 text-sm"
              >
                <option value="">自动按姓名匹配已有成员</option>
                {members.map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.name}
                    {m.relation ? `（${m.relation}）` : ""}
                  </option>
                ))}
              </select>
            </div>
          </div>

          {/* biome-ignore lint/a11y/noStaticElementInteractions: 拖放批量上传区域 */}
          <div
            onDragOver={(e) => {
              e.preventDefault();
              setDragging(true);
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={handleDrop}
            className={cn(
              "rounded-xl border-2 border-dashed px-6 py-8 text-center transition-colors",
              dragging ? "border-primary bg-primary/5" : "border-border hover:border-primary/40",
            )}
          >
            {uploading && uploadProgress ? (
              <div className="space-y-2">
                <Loader2 className="size-7 mx-auto animate-spin text-primary" />
                <div className="text-sm font-medium">
                  正在上传 {uploadProgress.done} / {uploadProgress.total}…
                </div>
                <p className="text-xs text-muted-foreground">
                  边传边开始后台识别，上传完成后即可安全离开页面或锁屏
                </p>
              </div>
            ) : (
              <>
                <Upload className="size-8 mx-auto text-primary mb-2" />
                <p className="text-sm font-medium">拖入或一次选择多张病历、处方、化验单、发票</p>
                <p className="text-xs text-muted-foreground mt-1">
                  支持 JPG / PNG / WebP / GIF 与 PDF（单文件 ≤ 50MB，自动分批上传）
                </p>
                <input
                  ref={fileInputRef}
                  id="batch-import-files"
                  type="file"
                  multiple
                  accept="image/*,.pdf,application/pdf"
                  className="sr-only"
                  onChange={(e) => {
                    if (e.target.files && e.target.files.length > 0) {
                      void handleFilesSelected(e.target.files);
                    }
                    e.target.value = "";
                  }}
                />
                <Button
                  className="mt-4"
                  disabled={aiConfigured === false}
                  onClick={() => fileInputRef.current?.click()}
                >
                  <Sparkles className="size-4" />
                  选择多份文件开始批量识别
                </Button>
              </>
            )}
          </div>
        </CardContent>
      </Card>

      {/* 当前批次进度与分区 */}
      {activeBatch && (
        <div className="space-y-4">
          <Card>
            <CardContent className="space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2 flex-wrap">
                  <Layers className="size-4 text-primary shrink-0" />
                  <span className="font-semibold text-sm">
                    批次进度（
                    {activeBatch.completed_count +
                      activeBatch.needs_member_count +
                      activeBatch.failed_count}{" "}
                    / {activeBatch.total_count}）
                  </span>
                  {hasInFlightTasks ? (
                    <Badge variant="info">
                      <Loader2 className="size-3 animate-spin" />
                      后台识别中
                    </Badge>
                  ) : (
                    <Badge variant="success">队列已完成</Badge>
                  )}
                  {activeBatch.merge_same_visit && (
                    <Badge variant="outline">智能合并同次就诊</Badge>
                  )}
                </div>
                <div className="flex flex-wrap gap-1.5">
                  <Badge variant="success">已入库 {activeBatch.completed_count}</Badge>
                  {activeBatch.merged_count > 0 && (
                    <Badge variant="info">已合并 {activeBatch.merged_count}</Badge>
                  )}
                  {activeBatch.pending_count + activeBatch.processing_count > 0 && (
                    <Badge variant="secondary">
                      进行中 {activeBatch.pending_count + activeBatch.processing_count}
                    </Badge>
                  )}
                  {activeBatch.needs_member_count > 0 && (
                    <Badge variant="warning">待指派 {activeBatch.needs_member_count}</Badge>
                  )}
                  {activeBatch.failed_count > 0 && (
                    <Badge variant="danger">失败 {activeBatch.failed_count}</Badge>
                  )}
                </div>
              </div>

              <div className="h-2 w-full rounded-full bg-muted overflow-hidden">
                <div
                  className="h-full bg-primary transition-all duration-300"
                  style={{ width: `${progressPct}%` }}
                />
              </div>
              {hasInFlightTasks && (
                <p className="text-xs text-muted-foreground">
                  后台持续处理中，可安全离开页面或锁屏，稍后回到本页或首页查看进度。
                </p>
              )}
            </CardContent>
          </Card>

          {/* 分区 1：待指派成员 */}
          {groupedTasks.needsMember.length > 0 && (
            <Card className="border-amber-500/40">
              <CardHeader className="pb-2">
                <CardTitle className="text-base flex items-center gap-2 text-amber-700 dark:text-amber-300">
                  <AlertTriangle className="size-4 shrink-0" />
                  待指派成员（{groupedTasks.needsMember.length} 项）
                </CardTitle>
                <CardDescription>
                  点击缩略图可放大查看原图；选定成员后立即入库并自动合入同日同院就诊记录。
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                {groupedTasks.bulkNameGroups.map(([name, list]) => (
                  <div
                    key={name}
                    className="rounded-lg border border-amber-500/30 bg-amber-500/10 px-3 py-2.5 flex flex-wrap items-center justify-between gap-2 text-sm"
                  >
                    <span>
                      有 <strong>{list.length}</strong> 项均识别出未建档姓名「
                      <strong>{name}</strong>」
                    </span>
                    <Button
                      size="sm"
                      disabled={actionBusyKey !== null}
                      onClick={() => void handleCreateAndAssign(list[0], name, true)}
                    >
                      <UserPlus className="size-4" />
                      新建「{name}」并归档全部 {list.length} 项
                    </Button>
                  </div>
                ))}

                <div className="space-y-3">
                  {groupedTasks.needsMember.map((task) => {
                    const draftName = newNames[task.id] ?? task.patient_name ?? "";
                    const isBusy = actionBusyKey !== null;
                    return (
                      <div
                        key={task.id}
                        className="rounded-lg border bg-card p-3 space-y-3 min-w-0 overflow-hidden"
                      >
                        <div className="flex items-start gap-3 min-w-0">
                          <button
                            type="button"
                            onClick={() => openTaskPreview(task)}
                            className="size-16 rounded-md border bg-muted shrink-0 overflow-hidden flex items-center justify-center cursor-pointer"
                            aria-label={`预览 ${task.original_name}`}
                          >
                            {task.attachment.kind === "image" ? (
                              <img
                                src={task.attachment.url}
                                alt={task.original_name}
                                className="w-full h-full object-cover"
                              />
                            ) : (
                              <FileText className="size-6 text-primary" />
                            )}
                          </button>

                          <div className="min-w-0 flex-1 space-y-1">
                            <div className="flex items-start justify-between gap-2 min-w-0">
                              <div className="font-medium text-sm truncate min-w-0 flex-1">
                                {task.record_title ?? task.original_name}
                              </div>
                              <Button
                                variant="ghost"
                                size="icon"
                                className="size-7 text-muted-foreground hover:text-destructive shrink-0"
                                disabled={isBusy}
                                aria-label={`丢弃 ${task.original_name}`}
                                onClick={() => void handleDeleteTask(task.id)}
                              >
                                <Trash2 className="size-3.5" />
                              </Button>
                            </div>
                            <div className="text-xs text-muted-foreground flex flex-wrap gap-x-2 gap-y-0.5">
                              <span>
                                识别姓名：{task.patient_name ? task.patient_name : "未检出"}
                              </span>
                              {task.record_type && (
                                <span>· {RECORD_TYPE_LABELS[task.record_type]}</span>
                              )}
                              {task.hospital && <span>· {task.hospital}</span>}
                              {task.visit_date && <span>· {task.visit_date}</span>}
                              {task.indicator_count > 0 && (
                                <span>· {task.indicator_count} 项指标</span>
                              )}
                            </div>
                            {task.ai_summary && (
                              <p className="text-xs text-muted-foreground line-clamp-2 break-words">
                                {task.ai_summary}
                              </p>
                            )}
                          </div>
                        </div>

                        {members.length > 0 && (
                          <div className="flex flex-wrap gap-1.5 items-center">
                            <span className="text-xs text-muted-foreground mr-1">归入：</span>
                            {members.map((m) => (
                              <Button
                                key={m.id}
                                variant="outline"
                                size="sm"
                                disabled={isBusy}
                                onClick={() => void handleAssignExisting(task, m.id)}
                              >
                                {m.name}
                              </Button>
                            ))}
                          </div>
                        )}

                        <form
                          onSubmit={(e: FormEvent) => {
                            e.preventDefault();
                            void handleCreateAndAssign(task, draftName, false);
                          }}
                          className="flex flex-col sm:flex-row gap-2"
                        >
                          <Input
                            placeholder="输入新成员姓名并创建归档"
                            value={draftName}
                            disabled={isBusy}
                            onChange={(e) =>
                              setNewNames((prev) => ({ ...prev, [task.id]: e.target.value }))
                            }
                            aria-label={`${task.original_name} 的新成员姓名`}
                          />
                          <Button
                            type="submit"
                            size="sm"
                            variant="secondary"
                            disabled={isBusy || !draftName.trim()}
                          >
                            <UserPlus className="size-4" />
                            新建并归档
                          </Button>
                        </form>
                      </div>
                    );
                  })}
                </div>
              </CardContent>
            </Card>
          )}

          {/* 分区 2：识别失败 */}
          {groupedTasks.failed.length > 0 && (
            <Card className="border-destructive/40">
              <CardHeader className="pb-2 flex-row items-center justify-between gap-2 space-y-0">
                <CardTitle className="text-base flex items-center gap-2 text-destructive">
                  <XCircle className="size-4 shrink-0" />
                  识别失败（{groupedTasks.failed.length} 项）
                </CardTitle>
                <Button
                  variant="outline"
                  size="sm"
                  disabled={actionBusyKey !== null}
                  onClick={() => void handleRetryAllFailed()}
                >
                  <RotateCcw className="size-4" />
                  重试全部失败项
                </Button>
              </CardHeader>
              <CardContent className="divide-y">
                {groupedTasks.failed.map((task) => (
                  <div
                    key={task.id}
                    className="py-2.5 flex flex-wrap items-center justify-between gap-2 text-sm min-w-0"
                  >
                    <div className="min-w-0 flex-1 space-y-0.5">
                      <div className="font-medium truncate">{task.original_name}</div>
                      <div className="text-xs text-destructive break-words">
                        {task.error_message ?? "AI 识别失败"}
                      </div>
                    </div>
                    <div className="flex items-center gap-1.5 shrink-0">
                      <Button
                        variant="outline"
                        size="sm"
                        disabled={actionBusyKey !== null}
                        onClick={() => void handleRetryTask(task.id)}
                      >
                        <RotateCcw className="size-3.5" />
                        重试
                      </Button>
                      <Button
                        variant="ghost"
                        size="icon"
                        className="size-8 text-muted-foreground hover:text-destructive"
                        disabled={actionBusyKey !== null}
                        aria-label={`移除 ${task.original_name}`}
                        onClick={() => void handleDeleteTask(task.id)}
                      >
                        <Trash2 className="size-4" />
                      </Button>
                    </div>
                  </div>
                ))}
              </CardContent>
            </Card>
          )}

          {/* 分区 3：识别中 / 排队中 */}
          {groupedTasks.active.length > 0 && (
            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="text-base">
                  识别队列（{groupedTasks.active.length} 项）
                </CardTitle>
              </CardHeader>
              <CardContent className="divide-y">
                {groupedTasks.active.map((task) => (
                  <div
                    key={task.id}
                    className="py-2 flex items-center justify-between gap-2 text-sm min-w-0"
                  >
                    <div className="min-w-0 flex-1">
                      <div className="truncate font-medium">{task.original_name}</div>
                      <div className="text-xs text-muted-foreground">
                        {formatFileSize(task.attachment.size)}
                      </div>
                    </div>
                    <Badge variant={task.status === "processing" ? "info" : "secondary"}>
                      {task.status === "processing" && <Loader2 className="size-3 animate-spin" />}
                      {taskStatusLabel(task.status)}
                    </Badge>
                  </div>
                ))}
              </CardContent>
            </Card>
          )}

          {/* 分区 4：已完成入库 */}
          {groupedTasks.completed.length > 0 && (
            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="text-base flex items-center gap-2 text-emerald-600 dark:text-emerald-300">
                  <CheckCircle2 className="size-4 shrink-0" />
                  已入库（{groupedTasks.completed.length} 项）
                </CardTitle>
              </CardHeader>
              <CardContent className="divide-y">
                {groupedTasks.completed.map((task) => (
                  <div
                    key={task.id}
                    className="py-2.5 flex flex-wrap items-center justify-between gap-2 text-sm min-w-0"
                  >
                    <div className="min-w-0 flex-1 space-y-0.5">
                      <div className="flex items-center gap-2 flex-wrap min-w-0">
                        <span className="font-medium truncate">
                          {task.record_title ?? task.original_name}
                        </span>
                        {task.merged_into_existing && (
                          <Badge variant="info">已合并至同次就诊</Badge>
                        )}
                      </div>
                      <div className="text-xs text-muted-foreground flex flex-wrap gap-x-2">
                        {task.member_name && <span>{task.member_name}</span>}
                        {task.hospital && <span>· {task.hospital}</span>}
                        {task.visit_date && <span>· {task.visit_date}</span>}
                        <span>· 源文件：{task.original_name}</span>
                      </div>
                    </div>
                    {task.record_id && (
                      <Button variant="ghost" size="sm" asChild className="shrink-0">
                        <Link to={`/records/${task.record_id}`}>
                          查看记录
                          <ExternalLink className="size-3.5" />
                        </Link>
                      </Button>
                    )}
                  </div>
                ))}
              </CardContent>
            </Card>
          )}
        </div>
      )}

      {/* 历史批次列表 */}
      {batches.length > 0 && (
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-sm font-semibold">最近批量导入批次</CardTitle>
          </CardHeader>
          <CardContent className="divide-y">
            {batches.map((b) => {
              const isCurrent = activeBatch?.id === b.id;
              const isRunning = b.pending_count + b.processing_count > 0;
              return (
                <div
                  key={b.id}
                  className={cn(
                    "py-2 flex flex-wrap items-center justify-between gap-2 text-sm",
                    isCurrent && "text-primary",
                  )}
                >
                  <button
                    type="button"
                    onClick={() => navigate(`/records/batch/${b.id}`)}
                    className="flex flex-wrap items-center gap-2 text-left min-w-0 flex-1 cursor-pointer"
                  >
                    <span className="font-medium truncate">{b.created_at}</span>
                    <Badge variant={isRunning ? "info" : "secondary"}>
                      {isRunning ? "处理中" : "已完成"}
                    </Badge>
                    <span className="text-xs text-muted-foreground">
                      共 {b.total_count} 项 · 入库 {b.completed_count}
                      {b.merged_count > 0 ? ` · 合并 ${b.merged_count}` : ""}
                      {b.needs_member_count > 0 ? ` · 待指派 ${b.needs_member_count}` : ""}
                      {b.failed_count > 0 ? ` · 失败 ${b.failed_count}` : ""}
                    </span>
                  </button>
                  {!isRunning && (
                    <Button
                      variant="ghost"
                      size="icon"
                      className="size-7 text-muted-foreground hover:text-destructive shrink-0"
                      disabled={actionBusyKey !== null}
                      aria-label={`清理批次 ${b.created_at}`}
                      onClick={() => void handleDeleteBatch(b.id)}
                    >
                      <Trash2 className="size-3.5" />
                    </Button>
                  )}
                </div>
              );
            })}
          </CardContent>
        </Card>
      )}

      <ImageLightbox
        images={lightboxImages}
        index={0}
        open={lightboxOpen}
        onClose={() => setLightboxOpen(false)}
        onChangeIndex={() => {}}
      />
    </div>
  );
}
