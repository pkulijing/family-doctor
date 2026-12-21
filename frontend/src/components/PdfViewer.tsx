import {
  ChevronLeft,
  ChevronRight,
  Download,
  ExternalLink,
  Loader2,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import * as pdfjsLib from "pdfjs-dist";
import workerUrl from "pdfjs-dist/build/pdf.worker.min.mjs?url";
import type {
  PDFDocumentLoadingTask,
  PDFDocumentProxy,
  RenderTask,
} from "pdfjs-dist/types/src/display/api";
import { useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";

pdfjsLib.GlobalWorkerOptions.workerSrc = workerUrl;

const SCALES = [0.75, 1, 1.25, 1.5] as const;

interface PdfViewerProps {
  url: string;
  fileName?: string;
}

export function PdfViewer({ url, fileName = "document.pdf" }: PdfViewerProps) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const activeRenderTaskRef = useRef<RenderTask | null>(null);
  const [pdfDoc, setPdfDoc] = useState<PDFDocumentProxy | null>(null);
  const [pageCount, setPageCount] = useState(0);
  const [pageNum, setPageNum] = useState(1);
  const [scaleIdx, setScaleIdx] = useState(1);
  const [loading, setLoading] = useState(true);
  const [rendering, setRendering] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [renderError, setRenderError] = useState<string | null>(null);

  const scale = SCALES[scaleIdx];

  useEffect(() => {
    let cancelled = false;
    let loadingTask: PDFDocumentLoadingTask | null = null;
    let loadedDoc: PDFDocumentProxy | null = null;

    setLoading(true);
    setLoadError(null);
    setRenderError(null);
    setPdfDoc(null);
    setPageCount(0);
    setPageNum(1);

    try {
      loadingTask = pdfjsLib.getDocument(url);
      loadingTask.promise
        .then((doc) => {
          if (cancelled) {
            void doc.destroy().catch(() => {});
            return;
          }
          loadedDoc = doc;
          setPdfDoc(doc);
          setPageCount(doc.numPages);
          setLoading(false);
        })
        .catch((err: unknown) => {
          if (cancelled) return;
          setLoadError(err instanceof Error ? err.message : "PDF 加载失败");
          setLoading(false);
        });
    } catch (err) {
      if (!cancelled) {
        setLoadError(err instanceof Error ? err.message : "PDF 初始化失败");
        setLoading(false);
      }
    }

    return () => {
      cancelled = true;
      // 先取消正在进行的渲染，再销毁文档资源，避免 pdfjs 在渲染中释放页面对象
      const running = activeRenderTaskRef.current;
      activeRenderTaskRef.current = null;
      running?.cancel();
      if (loadingTask) {
        void loadingTask.destroy().catch(() => {});
      }
      if (loadedDoc) {
        void loadedDoc.destroy().catch(() => {});
      }
    };
  }, [url]);

  useEffect(() => {
    if (!pdfDoc || !canvasRef.current) return;
    let cancelled = false;
    let renderTask: RenderTask | null = null;
    const canvas = canvasRef.current;

    const prevTask = activeRenderTaskRef.current;
    prevTask?.cancel();
    activeRenderTaskRef.current = null;

    setRenderError(null);
    setRendering(true);

    const startRender = async () => {
      if (prevTask) {
        await prevTask.promise.catch(() => {});
      }
      if (cancelled) return;
      const page = await pdfDoc.getPage(pageNum);
      if (cancelled) return;
      const viewport = page.getViewport({ scale });
      const dpr = window.devicePixelRatio || 1;
      const context = canvas.getContext("2d");
      if (!context) {
        setRendering(false);
        return;
      }
      canvas.width = Math.floor(viewport.width * dpr);
      canvas.height = Math.floor(viewport.height * dpr);
      canvas.style.width = `${Math.floor(viewport.width)}px`;
      canvas.style.height = `${Math.floor(viewport.height)}px`;
      context.setTransform(dpr, 0, 0, dpr, 0, 0);

      renderTask = page.render({ canvasContext: context, viewport, canvas });
      activeRenderTaskRef.current = renderTask;
      await renderTask.promise;
      if (!cancelled) {
        setRendering(false);
      }
    };

    startRender().catch((err: unknown) => {
      if (cancelled) return;
      if (err instanceof Error && err.name === "RenderingCancelledException") return;
      setRenderError(err instanceof Error ? err.message : "PDF 页面渲染失败");
      setRendering(false);
    });

    return () => {
      cancelled = true;
      if (renderTask) {
        renderTask.cancel();
        if (activeRenderTaskRef.current === renderTask) {
          activeRenderTaskRef.current = null;
        }
      }
    };
  }, [pdfDoc, pageNum, scale]);

  const handlePageInput = (raw: string) => {
    const parsed = Number.parseInt(raw, 10);
    if (Number.isNaN(parsed) || pageCount === 0) return;
    setPageNum(Math.min(Math.max(1, parsed), pageCount));
  };

  return (
    <div className="flex flex-col rounded-lg border bg-card overflow-hidden">
      <div className="flex flex-wrap items-center justify-between gap-2 px-3 py-2 border-b bg-muted/40 text-xs">
        <div className="flex items-center gap-1.5">
          <Button
            variant="ghost"
            size="icon"
            className="size-7"
            disabled={pageNum <= 1 || loading}
            onClick={() => setPageNum((p) => Math.max(1, p - 1))}
            aria-label="上一页"
          >
            <ChevronLeft className="size-4" />
          </Button>
          <div className="flex items-center gap-1">
            <input
              type="number"
              min={1}
              max={pageCount || 1}
              value={pageCount > 0 ? pageNum : ""}
              aria-label="页码"
              onChange={(e) => handlePageInput(e.target.value)}
              disabled={pageCount === 0}
              className="w-12 h-7 rounded border bg-background px-1.5 text-center text-xs"
            />
            <span className="text-muted-foreground">/ {pageCount || "-"}</span>
          </div>
          <Button
            variant="ghost"
            size="icon"
            className="size-7"
            disabled={pageNum >= pageCount || loading}
            onClick={() => setPageNum((p) => Math.min(pageCount, p + 1))}
            aria-label="下一页"
          >
            <ChevronRight className="size-4" />
          </Button>
        </div>

        <div className="flex items-center gap-1">
          <Button
            variant="ghost"
            size="icon"
            className="size-7"
            disabled={scaleIdx <= 0}
            onClick={() => setScaleIdx((i) => Math.max(0, i - 1))}
            aria-label="缩小"
          >
            <ZoomOut className="size-3.5" />
          </Button>
          <span className="w-10 text-center text-muted-foreground">{Math.round(scale * 100)}%</span>
          <Button
            variant="ghost"
            size="icon"
            className="size-7"
            disabled={scaleIdx >= SCALES.length - 1}
            onClick={() => setScaleIdx((i) => Math.min(SCALES.length - 1, i + 1))}
            aria-label="放大"
          >
            <ZoomIn className="size-3.5" />
          </Button>
          <Button variant="ghost" size="icon" className="size-7" asChild>
            <a
              href={url}
              target="_blank"
              rel="noreferrer"
              aria-label="新标签页打开 PDF"
              title="新标签页打开"
            >
              <ExternalLink className="size-3.5" />
            </a>
          </Button>
          <Button variant="ghost" size="icon" className="size-7" asChild>
            <a href={url} download={fileName} aria-label="下载 PDF" title="下载原文件">
              <Download className="size-3.5" />
            </a>
          </Button>
        </div>
      </div>

      {/* 顶部对齐避免高页面在 flex items-center 下顶部被裁切不可滚动，移除 justify-center 避免窄屏左侧被裁切 */}
      <div className="relative overflow-auto max-h-[70vh] min-h-[260px] flex items-start p-3 bg-muted/20">
        {loading && (
          <div className="flex items-center gap-2 text-sm text-muted-foreground self-center mx-auto">
            <Loader2 className="size-4 animate-spin" />
            正在加载 PDF…
          </div>
        )}
        {!loading && loadError && (
          <div className="text-center space-y-2 py-8 px-4 self-center mx-auto">
            <p className="text-sm text-destructive">{loadError}</p>
            <Button variant="outline" size="sm" asChild>
              <a href={url} download={fileName}>
                <Download className="size-4" />
                直接下载原文件
              </a>
            </Button>
          </div>
        )}
        {!loading && !loadError && (
          <div className="relative mx-auto w-fit">
            {renderError && (
              <div className="mb-2 rounded-lg border border-destructive/40 bg-destructive/10 px-3 py-2 text-xs text-destructive text-center">
                {renderError}（可尝试切换其他页码或下载原文件）
              </div>
            )}
            {/* 保留 canvas 挂载避免单页渲染失败后切回其他页无法恢复，且不加 max-w-full 防止与内联 height 冲突导致纵向拉伸 */}
            <canvas ref={canvasRef} className="block shadow-md rounded bg-white" />
            {rendering && (
              <div className="absolute top-2 right-2 rounded bg-background/80 px-2 py-1 text-xs text-muted-foreground flex items-center gap-1">
                <Loader2 className="size-3 animate-spin" />
                渲染中
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
