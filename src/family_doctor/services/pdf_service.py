"""PDF 内容提取服务：优先文本通道，文本过少时渲染 PNG 走视觉通道。"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

import pymupdf


class PdfProcessingError(RuntimeError):
    """PDF 打开、文本提取或页面渲染失败。"""


@dataclass(frozen=True)
class PdfExtractionResult:
    """PDF 提取结果。"""

    mode: Literal["text", "vision"]
    page_count: int
    rendered_pages: int
    truncated: bool
    text: str = ""
    images: list[bytes] = field(default_factory=list)


def extract_pdf_content(
    pdf_path: Path,
    *,
    max_vision_pages: int = 12,
    dpi: int = 150,
    min_text_chars: int = 100,
) -> PdfExtractionResult:
    """从 PDF 提取文字或渲染扫描页图片。"""
    if not pdf_path.is_file():
        raise PdfProcessingError(f"PDF 文件不存在：{pdf_path}")

    try:
        doc = pymupdf.open(pdf_path)
    except Exception as exc:
        raise PdfProcessingError(f"无法打开 PDF 文件：{exc}") from exc

    try:
        page_count = doc.page_count
        if page_count == 0:
            raise PdfProcessingError("PDF 文件不包含任何页面")

        sections: list[str] = []
        total_chars = 0
        for idx in range(page_count):
            page_text = (doc.load_page(idx).get_text("text") or "").strip()
            total_chars += len("".join(page_text.split()))
            if page_text:
                sections.append(f"--- 第 {idx + 1} 页 ---\n{page_text}")

        if total_chars >= min_text_chars:
            return PdfExtractionResult(
                mode="text",
                page_count=page_count,
                rendered_pages=0,
                truncated=False,
                text="\n\n".join(sections),
                images=[],
            )

        limit = max(1, max_vision_pages)
        render_count = min(page_count, limit)
        images: list[bytes] = []
        for idx in range(render_count):
            pixmap = doc.load_page(idx).get_pixmap(dpi=dpi, alpha=False)
            images.append(pixmap.tobytes("png"))

        return PdfExtractionResult(
            mode="vision",
            page_count=page_count,
            rendered_pages=render_count,
            truncated=page_count > render_count,
            text="\n\n".join(sections),
            images=images,
        )
    except PdfProcessingError:
        raise
    except Exception as exc:
        raise PdfProcessingError(f"PDF 解析失败：{exc}") from exc
    finally:
        doc.close()
