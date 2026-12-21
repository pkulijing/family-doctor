"""pdf_service 模块单元测试。"""

from pathlib import Path

import pymupdf
import pytest

from family_doctor.services.pdf_service import PdfProcessingError, extract_pdf_content


def _make_text_pdf(path: Path, text: str, pages: int = 2) -> None:
    doc = pymupdf.open()
    for idx in range(pages):
        page = doc.new_page()
        page.insert_text((72, 72), f"Page {idx + 1}: {text}")
    doc.save(path)
    doc.close()


def _make_blank_pdf(path: Path, pages: int) -> None:
    doc = pymupdf.open()
    for _ in range(pages):
        page = doc.new_page(width=300, height=400)
        page.draw_rect(pymupdf.Rect(20, 20, 280, 120), color=(0, 0, 0), fill=(0.9, 0.9, 0.9))
    doc.save(path)
    doc.close()


def test_extract_text_pdf_returns_text_mode(tmp_path: Path) -> None:
    pdf_path = tmp_path / "text_report.pdf"
    long_text = "Annual Health Checkup Report GLU 5.4 mmol/L ALT 22 U/L TC 4.8 mmol/L " * 3
    _make_text_pdf(pdf_path, long_text, pages=2)

    result = extract_pdf_content(pdf_path, max_vision_pages=5)
    assert result.mode == "text"
    assert result.page_count == 2
    assert result.truncated is False
    assert "Page 1" in result.text
    assert "Page 2" in result.text
    assert result.images == []


def test_extract_scanned_pdf_renders_png_and_truncates(tmp_path: Path) -> None:
    pdf_path = tmp_path / "scanned.pdf"
    _make_blank_pdf(pdf_path, pages=4)

    result = extract_pdf_content(pdf_path, max_vision_pages=2, dpi=72)
    assert result.mode == "vision"
    assert result.page_count == 4
    assert result.rendered_pages == 2
    assert result.truncated is True
    assert len(result.images) == 2
    assert all(img.startswith(b"\x89PNG") for img in result.images)


def test_extract_corrupted_pdf_raises(tmp_path: Path) -> None:
    bad_path = tmp_path / "corrupt.pdf"
    bad_path.write_bytes(b"not a valid pdf")

    with pytest.raises(PdfProcessingError):
        extract_pdf_content(bad_path)
