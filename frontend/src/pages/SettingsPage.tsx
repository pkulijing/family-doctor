import {
  CheckCircle2,
  Database,
  Download,
  Loader2,
  PlugZap,
  RefreshCw,
  XCircle,
} from "lucide-react";
import { type FormEvent, useEffect, useRef, useState } from "react";

import { aiApi, backupApi, healthApi, indicatorsApi, settingsApi } from "@/api/client";
import { type Theme, useTheme } from "@/components/theme-provider";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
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
import { Switch } from "@/components/ui/switch";
import { cn } from "@/lib/utils";
import type { AITestResult, HealthInfo, RenormalizePreview } from "@/types";

const AI_PRESETS = [
  {
    label: "OpenAI",
    base_url: "https://api.openai.com/v1",
    model: "gpt-4o-mini",
    vision_model: "gpt-4o",
  },
  {
    label: "通义千问",
    base_url: "https://dashscope.aliyuncs.com/compatible-mode/v1",
    model: "qwen-plus",
    vision_model: "qwen-vl-max",
  },
  {
    label: "DeepSeek",
    base_url: "https://api.deepseek.com/v1",
    model: "deepseek-chat",
    vision_model: "",
  },
  {
    label: "本地 Ollama",
    base_url: "http://127.0.0.1:11434/v1",
    model: "qwen2.5:7b",
    vision_model: "qwen2.5vl:7b",
  },
] as const;

const THEME_OPTIONS: { value: Theme; label: string }[] = [
  { value: "dark", label: "深色（默认）" },
  { value: "light", label: "浅色" },
  { value: "system", label: "跟随系统" },
];

export function SettingsPage() {
  const { theme, setTheme } = useTheme();
  const mountedRef = useRef(true);
  const actionSeqRef = useRef(0);

  const [baseUrl, setBaseUrl] = useState("");
  // apiKey 输入框始终留空，避免预填脱敏串导致直接粘贴新密钥拼接出错或遮蔽 placeholder
  const [apiKey, setApiKey] = useState("");
  const [apiKeyMasked, setApiKeyMasked] = useState("");
  const [hasApiKey, setHasApiKey] = useState(false);
  const [clearApiKey, setClearApiKey] = useState(false);
  const [model, setModel] = useState("");
  const [visionModel, setVisionModel] = useState("");
  const [timeoutSeconds, setTimeoutSeconds] = useState(90);
  const [maxPdfPages, setMaxPdfPages] = useState(12);
  const [health, setHealth] = useState<HealthInfo | null>(null);

  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [testing, setTesting] = useState(false);
  const [saveMsg, setSaveMsg] = useState<string | null>(null);
  const [testResult, setTestResult] = useState<AITestResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  // 历史指标无损重洗
  const renormSeqRef = useRef(0);
  const renormApplyingRef = useRef(false);
  const [renormOpen, setRenormOpen] = useState(false);
  const [removeInvoiceItems, setRemoveInvoiceItems] = useState(true);
  const [renormLoading, setRenormLoading] = useState(false);
  const [renormApplying, setRenormApplying] = useState(false);
  const [renormPreview, setRenormPreview] = useState<RenormalizePreview | null>(null);
  const [renormError, setRenormError] = useState<string | null>(null);

  const busy = saving || testing;

  useEffect(() => {
    mountedRef.current = true;
    let active = true;
    Promise.all([settingsApi.get(), healthApi.get()])
      .then(([s, h]) => {
        if (!active) return;
        setBaseUrl(s.base_url);
        setModel(s.model);
        setVisionModel(s.vision_model);
        setTimeoutSeconds(s.timeout_seconds);
        setMaxPdfPages(s.max_pdf_pages);
        setHasApiKey(s.has_api_key);
        setApiKeyMasked(s.api_key_masked);
        setApiKey("");
        setHealth(h);
      })
      .catch((err: unknown) => {
        if (active) setError(err instanceof Error ? err.message : "加载设置失败");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
      mountedRef.current = false;
      actionSeqRef.current += 1;
    };
  }, []);

  const applyPreset = (preset: (typeof AI_PRESETS)[number]) => {
    if (busy) return;
    actionSeqRef.current += 1;
    setBaseUrl(preset.base_url);
    setModel(preset.model);
    setVisionModel(preset.vision_model);
    setTestResult(null);
    setSaveMsg(null);
  };

  const handleSave = async (e: FormEvent) => {
    e.preventDefault();
    if (busy) return;
    const seq = actionSeqRef.current + 1;
    actionSeqRef.current = seq;
    setError(null);
    setSaveMsg(null);
    setTestResult(null);
    setSaving(true);
    try {
      const trimmedKey = apiKey.trim();
      const updated = await settingsApi.update({
        base_url: baseUrl.trim(),
        api_key: clearApiKey ? "" : trimmedKey || undefined,
        model: model.trim(),
        vision_model: visionModel.trim(),
        timeout_seconds: timeoutSeconds,
        max_pdf_pages: maxPdfPages,
        clear_api_key: clearApiKey,
      });
      if (!mountedRef.current || actionSeqRef.current !== seq) return;
      setHasApiKey(updated.has_api_key);
      setApiKeyMasked(updated.api_key_masked);
      setApiKey("");
      setClearApiKey(false);
      setSaveMsg("设置已保存并立即生效");
      healthApi
        .get()
        .then((h) => {
          if (mountedRef.current) setHealth(h);
        })
        .catch(() => {
          // 保存已成功，状态刷新失败不覆盖成功提示
        });
    } catch (err) {
      if (mountedRef.current && actionSeqRef.current === seq) {
        setError(err instanceof Error ? err.message : "保存失败");
      }
    } finally {
      if (mountedRef.current && actionSeqRef.current === seq) {
        setSaving(false);
      }
    }
  };

  const handleTest = async () => {
    if (busy || clearApiKey) return;
    const seq = actionSeqRef.current + 1;
    actionSeqRef.current = seq;
    setError(null);
    setSaveMsg(null);
    setTestResult(null);
    setTesting(true);
    try {
      const trimmedKey = apiKey.trim();
      const res = await aiApi.test({
        base_url: baseUrl.trim(),
        api_key: trimmedKey || undefined,
        model: model.trim(),
        vision_model: visionModel.trim(),
        timeout_seconds: timeoutSeconds,
      });
      if (mountedRef.current && actionSeqRef.current === seq) {
        setTestResult(res);
      }
    } catch (err) {
      if (mountedRef.current && actionSeqRef.current === seq) {
        setError(err instanceof Error ? err.message : "测试连接失败");
      }
    } finally {
      if (mountedRef.current && actionSeqRef.current === seq) {
        setTesting(false);
      }
    }
  };

  const loadRenormPreview = async (rmInvoice: boolean) => {
    const seq = renormSeqRef.current + 1;
    renormSeqRef.current = seq;
    setRenormLoading(true);
    setRenormError(null);
    // 先清空旧预览，防止新预览请求失败后旧结果仍可被误确认提交
    setRenormPreview(null);
    try {
      const data = await indicatorsApi.previewRenormalize(rmInvoice);
      if (mountedRef.current && renormSeqRef.current === seq) {
        setRenormPreview(data);
      }
    } catch (err) {
      if (mountedRef.current && renormSeqRef.current === seq) {
        setRenormError(err instanceof Error ? err.message : "预览重洗失败");
      }
    } finally {
      if (mountedRef.current && renormSeqRef.current === seq) {
        setRenormLoading(false);
      }
    }
  };

  const handleOpenRenormalize = () => {
    setRenormOpen(true);
    void loadRenormPreview(removeInvoiceItems);
  };

  const handleToggleRemoveInvoice = (checked: boolean) => {
    setRemoveInvoiceItems(checked);
    void loadRenormPreview(checked);
  };

  const handleApplyRenormalize = async () => {
    if (renormApplyingRef.current || renormApplying) return;
    renormApplyingRef.current = true;
    setRenormApplying(true);
    setRenormError(null);
    try {
      const res = await indicatorsApi.applyRenormalize(removeInvoiceItems);
      if (!mountedRef.current) return;
      renormSeqRef.current += 1;
      setRenormOpen(false);
      setRenormPreview(null);
      setSaveMsg(
        `历史指标重洗完成：去重指标 ${res.unique_canonical_before} → ${res.unique_canonical_after} 项，大类 ${res.unique_category_before} → ${res.unique_category_after} 类，更新 ${res.updated_count} 条、新增 ${res.inserted_count} 条、移除 ${res.deleted_count} 条。`,
      );
    } catch (err) {
      if (mountedRef.current) {
        setRenormError(err instanceof Error ? err.message : "执行重洗失败");
      }
    } finally {
      renormApplyingRef.current = false;
      if (mountedRef.current) setRenormApplying(false);
    }
  };

  if (loading) {
    return <div className="h-64 rounded-xl bg-muted animate-pulse" />;
  }

  return (
    <div className="max-w-3xl space-y-5">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">系统设置</h1>
        <p className="text-sm text-muted-foreground mt-1">
          配置 AI / OCR 接口、外观主题与数据备份；API Key 仅保存在服务端并始终脱敏显示
        </p>
      </div>

      {error && (
        <div className="rounded-lg border border-destructive/40 bg-destructive/10 px-4 py-3 text-sm text-destructive">
          {error}
        </div>
      )}
      {saveMsg && (
        <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-4 py-3 text-sm text-emerald-600 dark:text-emerald-300">
          {saveMsg}
        </div>
      )}

      {/* AI / OCR 配置 */}
      <Card>
        <CardHeader>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <CardTitle className="text-base">AI / OCR 识别接口</CardTitle>
              <CardDescription>
                兼容 OpenAI Chat Completions 协议（网页配置优先于环境变量）
              </CardDescription>
            </div>
            <Badge variant={health?.ai_configured ? "success" : "secondary"}>
              {health?.ai_configured ? "已就绪" : "未配置"}
            </Badge>
          </div>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="flex flex-wrap gap-2">
            <span className="text-xs text-muted-foreground self-center mr-1">快捷预设：</span>
            {AI_PRESETS.map((preset) => (
              <Button
                key={preset.label}
                variant="outline"
                size="sm"
                disabled={busy}
                onClick={() => applyPreset(preset)}
              >
                {preset.label}
              </Button>
            ))}
          </div>

          <form onSubmit={(e) => void handleSave(e)} className="space-y-4">
            <fieldset disabled={busy} className="space-y-4 disabled:opacity-75">
              <div className="space-y-1.5">
                <Label htmlFor="ai-base-url">接口地址（Base URL）</Label>
                <Input
                  id="ai-base-url"
                  placeholder="https://api.openai.com/v1"
                  value={baseUrl}
                  onChange={(e) => setBaseUrl(e.target.value)}
                />
              </div>

              <div className="space-y-1.5">
                <div className="flex items-center justify-between gap-2">
                  <Label htmlFor="ai-api-key">API Key</Label>
                  {hasApiKey && (
                    <div className="flex items-center gap-2 text-xs text-muted-foreground">
                      <Switch
                        id="ai-clear-key"
                        checked={clearApiKey}
                        onCheckedChange={setClearApiKey}
                      />
                      <Label htmlFor="ai-clear-key" className="text-xs font-normal">
                        清空已保存密钥
                      </Label>
                    </div>
                  )}
                </div>
                <Input
                  id="ai-api-key"
                  type="password"
                  autoComplete="off"
                  placeholder={
                    hasApiKey
                      ? `当前已保存：${apiKeyMasked}（留空则保留不变）`
                      : "输入完整 API Key，如 sk-..."
                  }
                  value={clearApiKey ? "" : apiKey}
                  disabled={clearApiKey}
                  onChange={(e) => setApiKey(e.target.value)}
                />
                {clearApiKey && (
                  <p className="text-xs text-amber-500">
                    已标记清空密钥：请先点击「保存设置」生效后再测试连接。
                  </p>
                )}
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div className="space-y-1.5">
                  <Label htmlFor="ai-model">文本 / 主模型</Label>
                  <Input
                    id="ai-model"
                    placeholder="如：gpt-4o-mini / qwen-plus"
                    value={model}
                    onChange={(e) => setModel(e.target.value)}
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="ai-vision-model">视觉模型（选填）</Label>
                  <Input
                    id="ai-vision-model"
                    placeholder="留空则沿用主模型"
                    value={visionModel}
                    onChange={(e) => setVisionModel(e.target.value)}
                  />
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div className="space-y-1.5">
                  <Label htmlFor="ai-timeout">单次请求超时（秒，5–600）</Label>
                  <Input
                    id="ai-timeout"
                    type="number"
                    min={5}
                    max={600}
                    value={timeoutSeconds}
                    onChange={(e) => setTimeoutSeconds(Number(e.target.value))}
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="ai-max-pages">扫描 PDF 最大解析页数（1–100）</Label>
                  <Input
                    id="ai-max-pages"
                    type="number"
                    min={1}
                    max={100}
                    value={maxPdfPages}
                    onChange={(e) => setMaxPdfPages(Number(e.target.value))}
                  />
                </div>
              </div>
            </fieldset>

            {testResult && (
              <div
                className={cn(
                  "rounded-lg border px-3 py-2 text-sm flex items-start gap-2",
                  testResult.ok
                    ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-600 dark:text-emerald-300"
                    : "border-destructive/40 bg-destructive/10 text-destructive",
                )}
              >
                {testResult.ok ? (
                  <CheckCircle2 className="size-4 shrink-0 mt-0.5" />
                ) : (
                  <XCircle className="size-4 shrink-0 mt-0.5" />
                )}
                <div>
                  <div>{testResult.message}</div>
                  <div className="text-xs opacity-80">
                    模型：{testResult.model} · 耗时：{testResult.latency_ms} ms
                  </div>
                </div>
              </div>
            )}

            <div className="flex flex-wrap justify-end gap-2 pt-2">
              <Button
                variant="outline"
                onClick={() => void handleTest()}
                disabled={busy || clearApiKey}
              >
                {testing ? (
                  <Loader2 className="size-4 animate-spin" />
                ) : (
                  <PlugZap className="size-4" />
                )}
                测试连接
              </Button>
              <Button type="submit" disabled={busy}>
                {saving ? "保存中…" : "保存设置"}
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      {/* 外观主题 */}
      <Card>
        <CardHeader>
          <CardTitle className="text-base">外观主题</CardTitle>
          <CardDescription>默认深色主题，切换后自动保存在本地浏览器</CardDescription>
        </CardHeader>
        <CardContent className="flex flex-wrap gap-2">
          {THEME_OPTIONS.map((opt) => (
            <Button
              key={opt.value}
              variant={theme === opt.value ? "default" : "outline"}
              onClick={() => setTheme(opt.value)}
            >
              {opt.label}
            </Button>
          ))}
        </CardContent>
      </Card>

      {/* 数据备份与运行状态 */}
      <Card>
        <CardHeader>
          <CardTitle className="text-base flex items-center gap-2">
            <Database className="size-4" />
            数据备份与系统状态
          </CardTitle>
          <CardDescription>
            JSON 导出不含任何 API Key；数据库热备份基于 SQLite VACUUM INTO
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="flex flex-wrap gap-2">
            <Button variant="outline" asChild>
              <a href={backupApi.dbUrl} download>
                <Download className="size-4" />
                下载 SQLite 热备份 (.db)
              </a>
            </Button>
            <Button variant="outline" asChild>
              <a href={backupApi.jsonUrl} download>
                <Download className="size-4" />
                导出 JSON 备份
              </a>
            </Button>
            <Button variant="secondary" onClick={handleOpenRenormalize}>
              <RefreshCw className="size-4" />
              重新标准化历史指标
            </Button>
          </div>
          {health && (
            <div className="rounded-lg bg-muted/40 p-3 text-xs text-muted-foreground space-y-1">
              <div>服务状态：{health.status === "ok" ? "正常" : health.status}</div>
              <div>数据库：{health.db_ok ? "已连接（WAL 模式）" : "异常"}</div>
              <div>数据目录：{health.data_dir}</div>
            </div>
          )}
        </CardContent>
      </Card>

      {/* 历史指标无损重洗预览弹窗 */}
      <Dialog
        open={renormOpen}
        onOpenChange={(open) => {
          if (renormApplying) return;
          if (!open) renormSeqRef.current += 1;
          setRenormOpen(open);
        }}
      >
        <DialogContent className="max-w-2xl max-h-[85vh] overflow-y-auto">
          <DialogHeader>
            <DialogTitle>重新标准化历史指标</DialogTitle>
            <DialogDescription>
              基于原始记录字段（raw_*）幂等重跑标准词典、复合拆分、单位换算与状态校验；绝不修改原始正文与附件。
            </DialogDescription>
          </DialogHeader>

          <div className="space-y-4">
            <div className="flex items-center justify-between gap-3 rounded-lg border p-3">
              <div className="space-y-0.5">
                <Label htmlFor="renorm-rm-invoice" className="text-sm font-medium">
                  同步移出误入指标表的纯发票金额项
                </Label>
                <p className="text-xs text-muted-foreground">
                  收费项目、金额合计与医保结算明细仍完整保留在对应记录的正文与原发票附件中
                </p>
              </div>
              <Switch
                id="renorm-rm-invoice"
                checked={removeInvoiceItems}
                disabled={renormLoading || renormApplying}
                onCheckedChange={handleToggleRemoveInvoice}
              />
            </div>

            {renormError && (
              <div className="rounded-lg border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm text-destructive">
                {renormError}
              </div>
            )}

            {renormLoading ? (
              <div className="py-10 flex items-center justify-center gap-2 text-sm text-muted-foreground">
                <Loader2 className="size-4 animate-spin" />
                正在模拟计算重洗影响…
              </div>
            ) : (
              renormPreview && (
                <div className="space-y-4">
                  <div className="grid grid-cols-2 sm:grid-cols-3 gap-2.5 text-sm">
                    <div className="rounded-lg border bg-muted/30 p-2.5">
                      <div className="text-xs text-muted-foreground">总指标条数</div>
                      <div className="font-semibold">
                        {renormPreview.total_before} → {renormPreview.total_after}
                      </div>
                    </div>
                    <div className="rounded-lg border bg-muted/30 p-2.5">
                      <div className="text-xs text-muted-foreground">去重指标名</div>
                      <div className="font-semibold">
                        {renormPreview.unique_canonical_before} →{" "}
                        {renormPreview.unique_canonical_after}
                      </div>
                    </div>
                    <div className="rounded-lg border bg-muted/30 p-2.5">
                      <div className="text-xs text-muted-foreground">检查大类</div>
                      <div className="font-semibold">
                        {renormPreview.unique_category_before} →{" "}
                        {renormPreview.unique_category_after}
                      </div>
                    </div>
                    <div className="rounded-lg border bg-muted/30 p-2.5">
                      <div className="text-xs text-muted-foreground">复合拆分项</div>
                      <div className="font-semibold">
                        {renormPreview.split_source_count} → {renormPreview.split_output_count}
                      </div>
                    </div>
                    <div className="rounded-lg border bg-muted/30 p-2.5">
                      <div className="text-xs text-muted-foreground">单位换算 / 状态修正</div>
                      <div className="font-semibold">
                        {renormPreview.unit_converted_count} / {renormPreview.status_fixed_count}
                      </div>
                    </div>
                    <div className="rounded-lg border bg-muted/30 p-2.5">
                      <div className="text-xs text-muted-foreground">假异常恢复 / 发票移出</div>
                      <div className="font-semibold">
                        {renormPreview.false_abnormal_fixed_count} /{" "}
                        {renormPreview.invoice_items_removed}
                      </div>
                    </div>
                  </div>

                  {renormPreview.samples.length > 0 && (
                    <div className="space-y-1.5">
                      <div className="text-xs font-medium text-muted-foreground">
                        变更抽样（最多展示 30 条）
                      </div>
                      <div className="max-h-56 overflow-y-auto divide-y rounded-lg border text-xs">
                        {renormPreview.samples.map((s) => (
                          <div
                            key={`${s.change_type}-${s.measured_at ?? ""}-${s.record_title ?? ""}-${s.before}-${s.after}`}
                            className="px-3 py-2 space-y-0.5"
                          >
                            <div className="flex items-center justify-between gap-2 text-muted-foreground">
                              <span className="truncate">
                                {s.measured_at ?? ""}
                                {s.record_title ? ` · ${s.record_title}` : ""}
                              </span>
                              <Badge variant="outline" className="text-[10px]">
                                {s.change_type}
                              </Badge>
                            </div>
                            <div className="line-through text-muted-foreground/80 break-words">
                              {s.before}
                            </div>
                            <div className="font-medium text-foreground break-words">{s.after}</div>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              )
            )}
          </div>

          <DialogFooter>
            <Button
              variant="outline"
              disabled={renormApplying}
              onClick={() => setRenormOpen(false)}
            >
              取消
            </Button>
            <Button
              disabled={renormLoading || renormApplying || !renormPreview}
              onClick={() => void handleApplyRenormalize()}
            >
              {renormApplying ? (
                <>
                  <Loader2 className="size-4 animate-spin" />
                  正在应用…
                </>
              ) : (
                "确认执行重洗"
              )}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
