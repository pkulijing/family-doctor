import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const { getDocumentMock } = vi.hoisted(() => ({
  getDocumentMock: vi.fn(),
}));

vi.mock("pdfjs-dist/build/pdf.worker.min.mjs?url", () => ({
  default: "/mock-pdf.worker.mjs",
}));

vi.mock("pdfjs-dist", () => ({
  GlobalWorkerOptions: { workerSrc: "" },
  getDocument: getDocumentMock,
}));

import { PdfViewer } from "@/components/PdfViewer";

function createFakeDoc(numPages = 3) {
  const destroy = vi.fn(() => Promise.resolve());
  const renderCancel = vi.fn();
  const page = {
    getViewport: ({ scale }: { scale: number }) => ({
      width: 400 * scale,
      height: 600 * scale,
    }),
    render: () => ({
      promise: Promise.resolve(),
      cancel: renderCancel,
    }),
  };
  return {
    doc: {
      numPages,
      getPage: vi.fn(() => Promise.resolve(page)),
      destroy,
    },
    destroy,
    renderCancel,
  };
}

beforeEach(() => {
  getDocumentMock.mockReset();
  HTMLCanvasElement.prototype.getContext = vi.fn(() => ({
    setTransform: vi.fn(),
  })) as unknown as typeof HTMLCanvasElement.prototype.getContext;
});

describe("PdfViewer", () => {
  it("正常渲染并支持翻页", async () => {
    const { doc } = createFakeDoc(3);
    const taskDestroy = vi.fn(() => Promise.resolve());
    getDocumentMock.mockReturnValue({
      promise: Promise.resolve(doc),
      destroy: taskDestroy,
    });

    render(<PdfViewer url="/uploads/sample.pdf" fileName="体检.pdf" />);

    await waitFor(() => {
      expect(screen.getByText("/ 3")).toBeInTheDocument();
      expect(doc.getPage).toHaveBeenCalledWith(1);
    });

    fireEvent.click(screen.getByRole("button", { name: "下一页" }));
    await waitFor(() => {
      expect(doc.getPage).toHaveBeenCalledWith(2);
    });
  });

  it("加载途中卸载会销毁 loadingTask 且不会将晚到的 doc 留在内存中", async () => {
    let resolveDoc!: (val: unknown) => void;
    const pendingPromise = new Promise((resolve) => {
      resolveDoc = resolve;
    });
    const taskDestroy = vi.fn(() => Promise.resolve());
    const { doc, destroy: docDestroy } = createFakeDoc(2);
    getDocumentMock.mockReturnValue({
      promise: pendingPromise,
      destroy: taskDestroy,
    });

    const { unmount } = render(<PdfViewer url="/uploads/slow.pdf" />);
    unmount();

    expect(taskDestroy).toHaveBeenCalledTimes(1);

    resolveDoc(doc);
    await Promise.resolve();
    await Promise.resolve();
    expect(docDestroy).toHaveBeenCalledTimes(1);
  });

  it("切换 URL 时销毁前一文档任务并重新加载新文档", async () => {
    const first = createFakeDoc(2);
    const firstTaskDestroy = vi.fn(() => Promise.resolve());
    const second = createFakeDoc(4);
    const secondTaskDestroy = vi.fn(() => Promise.resolve());

    getDocumentMock
      .mockReturnValueOnce({
        promise: Promise.resolve(first.doc),
        destroy: firstTaskDestroy,
      })
      .mockReturnValueOnce({
        promise: Promise.resolve(second.doc),
        destroy: secondTaskDestroy,
      });

    const { rerender } = render(<PdfViewer url="/uploads/a.pdf" />);
    await waitFor(() => expect(screen.getByText("/ 2")).toBeInTheDocument());

    rerender(<PdfViewer url="/uploads/b.pdf" />);
    await waitFor(() => expect(screen.getByText("/ 4")).toBeInTheDocument());

    expect(firstTaskDestroy).toHaveBeenCalledTimes(1);
    expect(first.destroy).toHaveBeenCalledTimes(1);
  });

  it("重复挂载/卸载以及翻页取消渲染均会调用 renderTask.cancel 与 destroy", async () => {
    const first = createFakeDoc(3);
    const firstTaskDestroy = vi.fn(() => Promise.resolve());
    const second = createFakeDoc(2);
    const secondTaskDestroy = vi.fn(() => Promise.resolve());

    getDocumentMock
      .mockReturnValueOnce({
        promise: Promise.resolve(first.doc),
        destroy: firstTaskDestroy,
      })
      .mockReturnValueOnce({
        promise: Promise.resolve(second.doc),
        destroy: secondTaskDestroy,
      });

    const mount1 = render(<PdfViewer url="/uploads/repeat.pdf" />);
    await waitFor(() => expect(first.doc.getPage).toHaveBeenCalledWith(1));
    fireEvent.click(screen.getByRole("button", { name: "下一页" }));
    await waitFor(() => expect(first.renderCancel).toHaveBeenCalled());
    mount1.unmount();
    expect(firstTaskDestroy).toHaveBeenCalledTimes(1);
    expect(first.destroy).toHaveBeenCalledTimes(1);

    const mount2 = render(<PdfViewer url="/uploads/repeat.pdf" />);
    await waitFor(() => expect(second.doc.getPage).toHaveBeenCalledWith(1));
    mount2.unmount();
    expect(secondTaskDestroy).toHaveBeenCalledTimes(1);
    expect(second.destroy).toHaveBeenCalledTimes(1);
  });
});
