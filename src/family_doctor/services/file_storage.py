"""本地附件存储服务：校验类型、限制体积、防路径穿越与物理删除。"""

from __future__ import annotations

import mimetypes
import re
import uuid
from dataclasses import dataclass
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Literal

from fastapi import UploadFile

MAX_FILE_SIZE_BYTES = 50 * 1024 * 1024
_READ_CHUNK_SIZE = 1024 * 1024

_IMAGE_EXTENSIONS = frozenset({".jpg", ".jpeg", ".png", ".webp", ".gif"})
_PDF_EXTENSIONS = frozenset({".pdf"})
_ALLOWED_EXTENSIONS = _IMAGE_EXTENSIONS | _PDF_EXTENSIONS
_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")


class FileValidationError(ValueError):
    """附件格式、大小或路径校验失败。"""


@dataclass(frozen=True)
class StoredAttachment:
    """已落盘的附件元数据。"""

    id: str
    filename: str
    url: str
    original_name: str
    mime_type: str
    size: int
    kind: Literal["image", "pdf"]

    def to_dict(self) -> dict[str, str | int]:
        return {
            "id": self.id,
            "filename": self.filename,
            "url": self.url,
            "original_name": self.original_name,
            "mime_type": self.mime_type,
            "size": self.size,
            "kind": self.kind,
        }


def sanitize_original_name(name: str | None) -> str:
    """保留中文字符并移除路径分隔符与控制字符。"""
    raw = (name or "").strip()
    if not raw:
        return "attachment"
    # 同时兼容 POSIX 与 Windows 风格路径前缀
    base = PureWindowsPath(PurePosixPath(raw).name).name
    cleaned = _CONTROL_CHARS.sub("", base).strip()
    if cleaned in ("", ".", ".."):
        return "attachment"
    if len(cleaned) <= 200:
        return cleaned
    ext = Path(cleaned).suffix
    if ext and len(ext) < 20:
        stem = cleaned[: 200 - len(ext)]
        return f"{stem}{ext}"
    return cleaned[:200]


def _classify_file(
    original_name: str, mime_type: str | None
) -> tuple[str, Literal["image", "pdf"], str]:
    ext = Path(original_name).suffix.lower()
    if ext not in _ALLOWED_EXTENSIONS:
        raise FileValidationError(f"不支持的文件类型：{ext or '未知'}（仅支持图片与 PDF）")

    guessed_mime, _ = mimetypes.guess_type(original_name)
    resolved_mime = (mime_type or "").strip().lower()
    if not resolved_mime or resolved_mime == "application/octet-stream":
        resolved_mime = guessed_mime or (
            "application/pdf" if ext in _PDF_EXTENSIONS else "image/jpeg"
        )

    if ext in _PDF_EXTENSIONS:
        if resolved_mime != "application/pdf":
            raise FileValidationError(f"PDF 文件 MIME 类型不匹配：{resolved_mime}")
        return ext, "pdf", resolved_mime

    if not resolved_mime.startswith("image/"):
        raise FileValidationError(f"图片文件 MIME 类型不匹配：{resolved_mime}")
    return ext, "image", resolved_mime


class FileStorage:
    """管理 DATA_DIR/uploads 下的附件持久化与安全清理。"""

    def __init__(self, uploads_dir: Path, max_file_size: int = MAX_FILE_SIZE_BYTES) -> None:
        self.uploads_dir = uploads_dir
        self.max_file_size = max_file_size
        self.uploads_dir.mkdir(parents=True, exist_ok=True)

    def save_bytes(
        self,
        data: bytes,
        original_name: str,
        mime_type: str | None = None,
    ) -> StoredAttachment:
        clean_name = sanitize_original_name(original_name)
        ext, kind, resolved_mime = _classify_file(clean_name, mime_type)

        if len(data) > self.max_file_size:
            limit_mb = self.max_file_size // (1024 * 1024) or 1
            raise FileValidationError(f"文件大小超过限制（最大 {limit_mb}MB）")

        att_id = uuid.uuid4().hex
        stored_name = f"{att_id}{ext}"
        target = self.uploads_dir / stored_name
        target.write_bytes(data)

        return StoredAttachment(
            id=att_id,
            filename=stored_name,
            url=f"/uploads/{stored_name}",
            original_name=clean_name,
            mime_type=resolved_mime,
            size=len(data),
            kind=kind,
        )

    async def save_upload_file(self, upload_file: UploadFile) -> StoredAttachment:
        att_id = uuid.uuid4().hex
        target: Path | None = None
        total_size = 0

        try:
            clean_name = sanitize_original_name(upload_file.filename)
            ext, kind, resolved_mime = _classify_file(clean_name, upload_file.content_type)
            stored_name = f"{att_id}{ext}"
            target = self.uploads_dir / stored_name

            with target.open("wb") as fh:
                while chunk := await upload_file.read(_READ_CHUNK_SIZE):
                    total_size += len(chunk)
                    if total_size > self.max_file_size:
                        limit_mb = self.max_file_size // (1024 * 1024) or 1
                        raise FileValidationError(f"文件大小超过限制（最大 {limit_mb}MB）")
                    fh.write(chunk)
        except BaseException:
            if target is not None and target.exists():
                target.unlink(missing_ok=True)
            raise
        finally:
            await upload_file.close()

        return StoredAttachment(
            id=att_id,
            filename=stored_name,
            url=f"/uploads/{stored_name}",
            original_name=clean_name,
            mime_type=resolved_mime,
            size=total_size,
            kind=kind,
        )

    def resolve_safe_path(self, filename_or_url: str) -> Path:
        """将文件名或 /uploads/<name> 校验为 uploads_dir 内的安全绝对路径。"""
        raw = (filename_or_url or "").strip()
        if raw.startswith("/uploads/"):
            raw = raw[len("/uploads/") :]
        if not raw or "/" in raw or "\\" in raw or raw in (".", "..") or ".." in raw:
            raise FileValidationError(f"非法附件路径：{filename_or_url!r}")

        base = self.uploads_dir.resolve()
        candidate = (base / raw).resolve()
        if candidate.parent != base:
            raise FileValidationError(f"附件路径越界：{filename_or_url!r}")
        return candidate

    def delete_file(self, filename_or_url: str) -> bool:
        """删除附件文件，文件不存在时幂等返回 False。"""
        path = self.resolve_safe_path(filename_or_url)
        try:
            path.unlink()
        except FileNotFoundError:
            return False
        return True
