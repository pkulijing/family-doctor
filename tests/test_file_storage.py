"""file_storage 模块单元测试。"""

import io
from pathlib import Path

import pytest
from fastapi import UploadFile

from family_doctor.services.file_storage import FileStorage, FileValidationError


def test_save_and_delete_valid_image_and_pdf(tmp_path: Path) -> None:
    storage = FileStorage(tmp_path / "uploads")

    img = storage.save_bytes(b"\x89PNG\r\n\x1a\nfake", "血常规/化验单.png", "image/png")
    assert img.kind == "image"
    assert img.original_name == "化验单.png"
    assert img.url == f"/uploads/{img.filename}"
    assert (tmp_path / "uploads" / img.filename).exists()

    pdf = storage.save_bytes(b"%PDF-1.4\nbody", "2026年度体检报告.pdf", "application/pdf")
    assert pdf.kind == "pdf"
    assert pdf.original_name == "2026年度体检报告.pdf"
    assert pdf.size == len(b"%PDF-1.4\nbody")

    assert storage.delete_file(img.url) is True
    assert not (tmp_path / "uploads" / img.filename).exists()
    assert storage.delete_file(img.url) is False


def test_reject_invalid_extension_and_oversized_file(tmp_path: Path) -> None:
    storage = FileStorage(tmp_path / "uploads", max_file_size=1024)

    with pytest.raises(FileValidationError, match="不支持的文件类型"):
        storage.save_bytes(b"hello", "malware.exe", "application/octet-stream")

    with pytest.raises(FileValidationError, match="超过限制"):
        storage.save_bytes(b"x" * 2048, "big.pdf", "application/pdf")

    assert list((tmp_path / "uploads").iterdir()) == []


@pytest.mark.parametrize(
    "bad_target",
    [
        "../secret.txt",
        "/uploads/../../etc/passwd",
        "subdir/file.pdf",
        "",
    ],
)
def test_resolve_and_delete_reject_path_traversal(tmp_path: Path, bad_target: str) -> None:
    storage = FileStorage(tmp_path / "uploads")
    with pytest.raises(FileValidationError):
        storage.delete_file(bad_target)


@pytest.mark.anyio
async def test_save_upload_file_cleans_up_on_oversize(tmp_path: Path) -> None:
    storage = FileStorage(tmp_path / "uploads", max_file_size=100)
    upload = UploadFile(file=io.BytesIO(b"a" * 250), filename="large.png")

    with pytest.raises(FileValidationError, match="超过限制"):
        await storage.save_upload_file(upload)

    assert list((tmp_path / "uploads").iterdir()) == []


@pytest.mark.anyio
async def test_save_upload_file_success(tmp_path: Path) -> None:
    storage = FileStorage(tmp_path / "uploads", max_file_size=1024)
    upload = UploadFile(file=io.BytesIO(b"%PDF-1.4 sample"), filename="体检报告.pdf")
    att = await storage.save_upload_file(upload)
    assert att.kind == "pdf"
    assert att.original_name == "体检报告.pdf"
    assert (tmp_path / "uploads" / att.filename).read_bytes() == b"%PDF-1.4 sample"
