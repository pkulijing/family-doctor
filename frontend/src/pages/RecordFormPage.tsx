import {
  AlertTriangle,
  ArrowLeft,
  FileText,
  Loader2,
  Sparkles,
  Trash2,
  Upload,
} from "lucide-react";
import { type DragEvent, type FormEvent, useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";

import { ApiError, aiApi, membersApi, recordsApi } from "@/api/client";
import { type EditableIndicator, IndicatorEditor } from "@/components/IndicatorEditor";
import { PdfViewer } from "@/components/PdfViewer";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { cn } from "@/lib/utils";
import {
  type Attachment,
  formatFileSize,
  type Member,
  RECORD_TYPE_LABELS,
  type RecordType,
} from "@/types";

const MAX_SIZE_BYTES = 50 * 1024 * 1024;

interface PendingFile {
  id: string;
  file: File;
  previewUrl: string;
  kind: "image" | "pdf";
}

function makePending(file: File): PendingFile {
  const isPdf = file.type === "application/pdf" || file.name.toLowerCase().endsWith(".pdf");
  return {
    id: `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
    file,
    previewUrl: URL.createObjectURL(file),
    kind: isPdf ? "pdf" : "image",
  };
}

function revokeAll(list: PendingFile[]) {
  for (const pf of list) {
    URL.revokeObjectURL(pf.previewUrl);
  }
}

export function RecordFormPage() {
  const { id } = useParams();
  const isEdit = Boolean(id);
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const mountedRef = useRef(true);
  const aiSeqRef = useRef(0);
  const submitSeqRef = useRef(0);
  const pendingRef = useRef<PendingFile[]>([]);

  const [members, setMembers] = useState<Member[]>([]);
  const [memberId, setMemberId] = useState(searchParams.get("member_id") ?? "");
  const [type, setType] = useState<RecordType>(
    (searchParams.get("type") as RecordType | null) ?? "report",
  );
  const [title, setTitle] = useState("");
  const [visitDate, setVisitDate] = useState("");
  const [hospital, setHospital] = useState("");
  const [department, setDepartment] = useState("");
  const [doctor, setDoctor] = useState("");
  const [content, setContent] = useState("");
  const [aiSummary, setAiSummary] = useState("");
  const [ocrRaw, setOcrRaw] = useState("");
  const [tagsText, setTagsText] = useState("");
  const [indicators, setIndicators] = useState<EditableIndicator[]>([]);

  const [existingAttachments, setExistingAttachments] = useState<Attachment[]>([]);
  const [pendingFiles, setPendingFiles] = useState<PendingFile[]>([]);
  pendingRef.current = pendingFiles;

  const [selectedPreview, setSelectedPreview] = useState<string | null>(null);
  const [dragging, setDragging] = useState(false);

  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [parsing, setParsing] = useState(false);
  const [aiWarnings, setAiWarnings] = useState<string[]>([]);
  const [aiConfigHint, setAiConfigHint] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      aiSeqRef.current += 1;
      submitSeqRef.current += 1;
      revokeAll(pendingRef.current);
    };
  }, []);

  useEffect(() => {
    let active = true;
    // 路由从编辑切回新建或切到另一条记录时，先完整清空本地表单并作废在途 AI/提交请求
    aiSeqRef.current += 1;
    submitSeqRef.current += 1;
    revokeAll(pendingRef.current);
    setPendingFiles([]);
    setExistingAttachments([]);
    setSelectedPreview(null);
    setTitle("");
    setVisitDate("");
    setHospital("");
    setDepartment("");
    setDoctor("");
    setContent("");
    setAiSummary("");
    setOcrRaw("");
    setTagsText("");
    setIndicators([]);
    setType((searchParams.get("type") as RecordType | null) ?? "report");
    setMemberId(searchParams.get("member_id") ?? "");
    setAiWarnings([]);
    setAiConfigHint(false);
    setParsing(false);
    setSaving(false);
    setError(null);

    async function load() {
      try {
        setLoading(true);
        const mList = await membersApi.list();
        if (!active) return;
        setMembers(mList);

        if (id) {
          const detail = await recordsApi.get(id);
          if (!active) return;
          setMemberId(detail.member_id);
          setType(detail.type);
          setTitle(detail.title ?? "");
          setVisitDate(detail.visit_date ?? "");
          setHospital(detail.hospital ?? "");
          setDepartment(detail.department ?? "");
          setDoctor(detail.doctor ?? "");
          setContent(detail.content ?? "");
          setAiSummary(detail.ai_summary ?? "");
          setOcrRaw(detail.ocr_raw ?? "");
          setTagsText(detail.tags.join(", "));
          setExistingAttachments(detail.attachments);
          setIndicators(
            detail.indicators.map((ind) => ({
              _key: ind.id,
              category: ind.category,
              name: ind.name,
              canonical_name: ind.canonical_name,
              code: ind.code,
              value_num: ind.value_num,
              value_text: ind.value_text,
              unit: ind.unit,
              ref_low: ind.ref_low,
              ref_high: ind.ref_high,
              ref_range: ind.ref_range,
              status: ind.status,
              measured_at: ind.measured_at,
              notes: ind.notes,
            })),
          );
          if (detail.attachments.length > 0) {
            setSelectedPreview(detail.attachments[0].id);
          }
        } else if (!searchParams.get("member_id") && mList.length > 0) {
          setMemberId(mList[0].id);
        }
      } catch (err) {
        if (active) setError(err instanceof Error ? err.message : "加载数据失败");
      } finally {
        if (active) setLoading(false);
      }
    }
    void load();
    return () => {
      active = false;
    };
  }, [id, searchParams]);

  const addFiles = (fileList: FileList | File[]) => {
    const incoming = Array.from(fileList);
    const rejected: string[] = [];
    const added: PendingFile[] = [];

    for (const file of incoming) {
      if (file.size > MAX_SIZE_BYTES) {
        rejected.push(`${file.name} 超过 50MB 限制`);
        continue;
      }
      const lower = file.name.toLowerCase();
      const validExt = /\.(pdf|png|jpe?g|webp|gif)$/.test(lower);
      if (!validExt) {
        rejected.push(`${file.name} 格式不支持（仅图片与 PDF）`);
        continue;
      }
      added.push(makePending(file));
    }

    if (rejected.length > 0) {
      setError(rejected.join("；"));
    } else {
      setError(null);
    }
    if (added.length > 0) {
      setPendingFiles((prev) => [...prev, ...added]);
      setSelectedPreview(added[0].id);
    }
  };

  const removePending = (pf: PendingFile) => {
    URL.revokeObjectURL(pf.previewUrl);
    setPendingFiles((prev) => prev.filter((item) => item.id !== pf.id));
    if (selectedPreview === pf.id) setSelectedPreview(null);
  };

  const removeExisting = (attId: string) => {
    setExistingAttachments((prev) => prev.filter((a) => a.id !== attId));
    if (selectedPreview === attId) setSelectedPreview(null);
  };

  const handleDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setDragging(false);
    if (parsing || saving) return;
    if (e.dataTransfer.files.length > 0) {
      addFiles(e.dataTransfer.files);
    }
  };

  const handleAiParse = async () => {
    if (saving || parsing) return;
    if (pendingFiles.length === 0 && !id) {
      setError("请先上传至少一张单据图片或 PDF 文件");
      return;
    }
    const seq = aiSeqRef.current + 1;
    aiSeqRef.current = seq;
    setError(null);
    setAiWarnings([]);
    setAiConfigHint(false);
    setParsing(true);
    try {
      const result =
        pendingFiles.length > 0
          ? await aiApi.parseFiles(pendingFiles.map((p) => p.file))
          : await aiApi.parseRecord(id as string);

      if (!mountedRef.current || aiSeqRef.current !== seq) return;
      if (result.type) setType(result.type);
      if (result.title) setTitle(result.title);
      if (result.hospital) setHospital(result.hospital);
      if (result.department) setDepartment(result.department);
      if (result.doctor) setDoctor(result.doctor);
      if (result.visit_date) setVisitDate(result.visit_date);
      if (result.ai_summary) setAiSummary(result.ai_summary);
      if (result.content) setContent(result.content);
      if (result.ocr_raw) setOcrRaw(result.ocr_raw);
      if (result.indicators.length > 0) {
        setIndicators(
          result.indicators.map((ind, idx) => ({
            ...ind,
            _key: `ai-${Date.now()}-${idx}`,
          })),
        );
      }
      setAiWarnings(result.warnings);
    } catch (err) {
      if (!mountedRef.current || aiSeqRef.current !== seq) return;
      if (err instanceof ApiError && err.status === 400 && err.message.includes("AI_")) {
        setAiConfigHint(true);
      }
      setError(err instanceof Error ? err.message : "AI 解析失败");
    } finally {
      if (mountedRef.current && aiSeqRef.current === seq) {
        setParsing(false);
      }
    }
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (parsing || saving) return;
    if (!memberId) {
      setError("请先选择或创建家庭成员");
      return;
    }
    const seq = submitSeqRef.current + 1;
    submitSeqRef.current = seq;
    setError(null);
    setSaving(true);
    try {
      const fd = new FormData();
      fd.append("member_id", memberId);
      fd.append("type", type);
      fd.append("title", title.trim());
      fd.append("visit_date", visitDate);
      fd.append("hospital", hospital.trim());
      fd.append("department", department.trim());
      fd.append("doctor", doctor.trim());
      fd.append("content", content.trim());
      fd.append("ai_summary", aiSummary.trim());
      if (ocrRaw) fd.append("ocr_raw", ocrRaw);

      const tags = tagsText
        .split(/[,，\s]+/)
        .map((t) => t.trim())
        .filter(Boolean);
      fd.append("tags_json", JSON.stringify(tags));

      const cleanIndicators = indicators
        .filter((i) => i.name.trim() !== "")
        .map(({ _key, ...rest }) => ({
          ...rest,
          name: rest.name.trim(),
          value_text: rest.value_text.trim(),
        }));
      fd.append("indicators_json", JSON.stringify(cleanIndicators));

      if (isEdit) {
        fd.append("keep_attachment_ids", JSON.stringify(existingAttachments.map((a) => a.id)));
      }
      for (const pf of pendingFiles) {
        fd.append("files", pf.file);
      }

      const saved = id ? await recordsApi.update(id, fd) : await recordsApi.create(fd);
      if (!mountedRef.current || submitSeqRef.current !== seq) return;
      navigate(`/records/${saved.id}`, { replace: true });
    } catch (err) {
      if (mountedRef.current && submitSeqRef.current === seq) {
        setError(err instanceof Error ? err.message : "保存记录失败");
      }
    } finally {
      if (mountedRef.current && submitSeqRef.current === seq) {
        setSaving(false);
      }
    }
  };

  const previewItem = useMemo(() => {
    const all = [
      ...existingAttachments.map((a) => ({
        id: a.id,
        url: a.url,
        name: a.original_name,
        kind: a.kind,
      })),
      ...pendingFiles.map((p) => ({
        id: p.id,
        url: p.previewUrl,
        name: p.file.name,
        kind: p.kind,
      })),
    ];
    if (all.length === 0) return null;
    return all.find((item) => item.id === selectedPreview) ?? all[0];
  }, [existingAttachments, pendingFiles, selectedPreview]);

  if (loading) {
    return <div className="h-80 rounded-xl bg-muted animate-pulse" />;
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <Button variant="ghost" size="icon" onClick={() => navigate(-1)} aria-label="返回">
            <ArrowLeft className="size-4" />
          </Button>
          <h1 className="text-xl font-bold">{isEdit ? "编辑医疗记录" : "添加体检 / 就诊记录"}</h1>
        </div>
        <Button
          variant="secondary"
          onClick={() => void handleAiParse()}
          disabled={
            parsing || saving || (pendingFiles.length === 0 && existingAttachments.length === 0)
          }
        >
          {parsing ? <Loader2 className="size-4 animate-spin" /> : <Sparkles className="size-4" />}
          {parsing ? "AI 解析中…" : "AI 智能识别"}
        </Button>
      </div>

      {members.length === 0 && (
        <div className="rounded-lg border border-amber-500/40 bg-amber-500/10 px-4 py-3 text-sm flex items-center justify-between gap-2">
          <span>还没有家庭成员，请先创建成员后再录入记录。</span>
          <Button size="sm" asChild>
            <Link to="/members/add">去添加成员</Link>
          </Button>
        </div>
      )}

      {error && (
        <div className="rounded-lg border border-destructive/40 bg-destructive/10 px-4 py-3 text-sm text-destructive flex flex-wrap items-center justify-between gap-2">
          <span>{error}</span>
          {aiConfigHint && (
            <Button variant="outline" size="sm" asChild>
              <Link to="/settings">前往系统设置配置 AI</Link>
            </Button>
          )}
        </div>
      )}

      {aiWarnings.length > 0 && (
        <div className="rounded-lg border border-amber-500/40 bg-amber-500/10 px-4 py-3 text-sm space-y-1">
          <div className="font-medium flex items-center gap-1.5 text-amber-600 dark:text-amber-300">
            <AlertTriangle className="size-4" />
            AI 解析提醒
          </div>
          {aiWarnings.map((w) => (
            <p key={w} className="text-xs text-muted-foreground">
              • {w}
            </p>
          ))}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
        {/* 左侧表单 */}
        <form onSubmit={(e) => void handleSubmit(e)} className="lg:col-span-7 space-y-5">
          <fieldset disabled={parsing || saving} className="space-y-5 disabled:opacity-75">
            {/* 附件上传区 */}
            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="text-base">单据图片 / 体检报告 PDF</CardTitle>
              </CardHeader>
              <CardContent className="space-y-3">
                {/* biome-ignore lint/a11y/noStaticElementInteractions: 拖放文件上传区域 */}
                <div
                  onDragOver={(e) => {
                    e.preventDefault();
                    setDragging(true);
                  }}
                  onDragLeave={() => setDragging(false)}
                  onDrop={handleDrop}
                  className={cn(
                    "rounded-lg border-2 border-dashed p-5 text-center transition-colors",
                    dragging ? "border-primary bg-primary/5" : "border-border",
                  )}
                >
                  <Upload className="size-6 mx-auto text-muted-foreground mb-2" />
                  <p className="text-sm font-medium">拖拽文件到此处，或点击选择</p>
                  <p className="text-xs text-muted-foreground mt-1">
                    支持 JPG / PNG / WebP / GIF 与 PDF（单文件 ≤ 50MB）
                  </p>
                  <input
                    ref={fileInputRef}
                    id="record-files"
                    type="file"
                    multiple
                    accept="image/*,.pdf,application/pdf"
                    className="sr-only"
                    onChange={(e) => {
                      if (e.target.files) addFiles(e.target.files);
                      e.target.value = "";
                    }}
                  />
                  <Button
                    variant="outline"
                    size="sm"
                    className="mt-3"
                    onClick={() => fileInputRef.current?.click()}
                  >
                    选择文件
                  </Button>
                </div>

                {(existingAttachments.length > 0 || pendingFiles.length > 0) && (
                  <div className="space-y-2">
                    {existingAttachments.map((att) => (
                      <div
                        key={att.id}
                        className={cn(
                          "flex items-center justify-between gap-2 rounded-lg border px-3 py-2 text-sm",
                          previewItem?.id === att.id && "border-primary bg-primary/5",
                        )}
                      >
                        <button
                          type="button"
                          onClick={() => setSelectedPreview(att.id)}
                          className="flex items-center gap-2 min-w-0 flex-1 text-left cursor-pointer"
                        >
                          <FileText className="size-4 shrink-0 text-primary" />
                          <span className="truncate">{att.original_name}</span>
                          <Badge variant="outline">{att.kind === "pdf" ? "PDF" : "图片"}</Badge>
                          <span className="text-xs text-muted-foreground shrink-0">
                            {formatFileSize(att.size)}
                          </span>
                        </button>
                        <Button
                          variant="ghost"
                          size="icon"
                          className="size-7 text-muted-foreground hover:text-destructive"
                          aria-label={`移除 ${att.original_name}`}
                          onClick={() => removeExisting(att.id)}
                        >
                          <Trash2 className="size-3.5" />
                        </Button>
                      </div>
                    ))}
                    {pendingFiles.map((pf) => (
                      <div
                        key={pf.id}
                        className={cn(
                          "flex items-center justify-between gap-2 rounded-lg border px-3 py-2 text-sm",
                          previewItem?.id === pf.id && "border-primary bg-primary/5",
                        )}
                      >
                        <button
                          type="button"
                          onClick={() => setSelectedPreview(pf.id)}
                          className="flex items-center gap-2 min-w-0 flex-1 text-left cursor-pointer"
                        >
                          <FileText className="size-4 shrink-0 text-emerald-500" />
                          <span className="truncate">{pf.file.name}</span>
                          <Badge variant="success">待上传</Badge>
                          <span className="text-xs text-muted-foreground shrink-0">
                            {formatFileSize(pf.file.size)}
                          </span>
                        </button>
                        <Button
                          variant="ghost"
                          size="icon"
                          className="size-7 text-muted-foreground hover:text-destructive"
                          aria-label={`取消上传 ${pf.file.name}`}
                          onClick={() => removePending(pf)}
                        >
                          <Trash2 className="size-3.5" />
                        </Button>
                      </div>
                    ))}
                  </div>
                )}
              </CardContent>
            </Card>

            {/* 基本信息 */}
            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="text-base">就诊与报告信息</CardTitle>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                  <div className="space-y-1.5">
                    <Label htmlFor="record-member">家庭成员</Label>
                    <select
                      id="record-member"
                      value={memberId}
                      onChange={(e) => setMemberId(e.target.value)}
                      required
                      className="h-9 w-full rounded-md border border-input bg-background px-3 text-sm"
                    >
                      <option value="">请选择成员</option>
                      {members.map((m) => (
                        <option key={m.id} value={m.id}>
                          {m.name}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className="space-y-1.5">
                    <Label htmlFor="record-type">记录类型</Label>
                    <select
                      id="record-type"
                      value={type}
                      onChange={(e) => setType(e.target.value as RecordType)}
                      className="h-9 w-full rounded-md border border-input bg-background px-3 text-sm"
                    >
                      {(Object.keys(RECORD_TYPE_LABELS) as RecordType[]).map((k) => (
                        <option key={k} value={k}>
                          {RECORD_TYPE_LABELS[k]}
                        </option>
                      ))}
                    </select>
                  </div>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                  <div className="space-y-1.5">
                    <Label htmlFor="record-title">标题</Label>
                    <Input
                      id="record-title"
                      placeholder="如：2026年度体检报告"
                      value={title}
                      onChange={(e) => setTitle(e.target.value)}
                    />
                  </div>
                  <div className="space-y-1.5">
                    <Label htmlFor="record-date">体检 / 就诊日期</Label>
                    <Input
                      id="record-date"
                      type="date"
                      value={visitDate}
                      onChange={(e) => setVisitDate(e.target.value)}
                    />
                  </div>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
                  <div className="space-y-1.5">
                    <Label htmlFor="record-hospital">医院 / 机构</Label>
                    <Input
                      id="record-hospital"
                      placeholder="如：北京协和医院"
                      value={hospital}
                      onChange={(e) => setHospital(e.target.value)}
                    />
                  </div>
                  <div className="space-y-1.5">
                    <Label htmlFor="record-dept">科室</Label>
                    <Input
                      id="record-dept"
                      placeholder="如：体检中心 / 内科"
                      value={department}
                      onChange={(e) => setDepartment(e.target.value)}
                    />
                  </div>
                  <div className="space-y-1.5">
                    <Label htmlFor="record-doctor">医生</Label>
                    <Input
                      id="record-doctor"
                      placeholder="医生姓名"
                      value={doctor}
                      onChange={(e) => setDoctor(e.target.value)}
                    />
                  </div>
                </div>

                <div className="space-y-1.5">
                  <Label htmlFor="record-ai-summary">AI 摘要 / 重点结论</Label>
                  <Textarea
                    id="record-ai-summary"
                    rows={2}
                    placeholder="重点结论、异常项与建议"
                    value={aiSummary}
                    onChange={(e) => setAiSummary(e.target.value)}
                  />
                </div>

                <div className="space-y-1.5">
                  <Label htmlFor="record-content">详细内容</Label>
                  <Textarea
                    id="record-content"
                    rows={4}
                    placeholder="记录诊断结果、检查所见、医嘱等"
                    value={content}
                    onChange={(e) => setContent(e.target.value)}
                  />
                </div>

                <div className="space-y-1.5">
                  <Label htmlFor="record-tags">标签（逗号或空格分隔）</Label>
                  <Input
                    id="record-tags"
                    placeholder="如：年度体检, 复查"
                    value={tagsText}
                    onChange={(e) => setTagsText(e.target.value)}
                  />
                </div>
              </CardContent>
            </Card>

            {/* 指标编辑器 */}
            <Card>
              <CardContent>
                <IndicatorEditor items={indicators} onChange={setIndicators} />
              </CardContent>
            </Card>
          </fieldset>

          <div className="flex justify-end gap-2">
            <Button variant="outline" onClick={() => navigate(-1)} disabled={saving}>
              取消
            </Button>
            <Button type="submit" disabled={saving || parsing || members.length === 0}>
              {saving ? "保存中…" : parsing ? "请等待 AI 解析…" : isEdit ? "保存修改" : "保存记录"}
            </Button>
          </div>
        </form>

        {/* 右侧实时预览（桌面端并排） */}
        <div className="lg:col-span-5 lg:sticky lg:top-6 space-y-3">
          <div className="text-sm font-medium text-muted-foreground">附件实时预览</div>
          {!previewItem ? (
            <div className="rounded-xl border border-dashed p-10 text-center text-sm text-muted-foreground">
              上传图片或 PDF 后，可在此处并排查看并核对指标
            </div>
          ) : previewItem.kind === "pdf" ? (
            <PdfViewer url={previewItem.url} fileName={previewItem.name} />
          ) : (
            <div className="rounded-xl border overflow-hidden bg-card p-2">
              <img
                src={previewItem.url}
                alt={previewItem.name}
                className="w-full h-auto max-h-[70vh] object-contain rounded"
              />
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
