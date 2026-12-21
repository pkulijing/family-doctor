"""应用配置与 .env.local 加载。"""

from __future__ import annotations

import math
import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class AppConfig:
    """应用运行时配置。"""

    data_dir: Path = Path("./data")
    host: str = "0.0.0.0"
    port: int = 8080
    static_dir: Path | None = None
    ai_base_url: str = ""
    ai_api_key: str = ""
    ai_model: str = ""
    ai_vision_model: str = ""
    ai_timeout_seconds: float = 90.0
    ai_max_pdf_pages: int = 12


def parse_env_file(env_file: Path) -> dict[str, str]:
    """解析简单的 KEY=VALUE .env 文件，不污染进程环境变量。"""
    if not env_file.is_file():
        return {}

    values: dict[str, str] = {}
    for raw_line in env_file.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].strip()
        if "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
            val = val[1:-1]
        if key:
            values[key] = val
    return values


def _parse_int(
    raw: str | None, default: int, *, min_value: int, max_value: int | None = None
) -> int:
    if raw is None or raw.strip() == "":
        return default
    try:
        parsed = int(raw.strip())
    except ValueError:
        return default
    if parsed < min_value:
        return default
    if max_value is not None and parsed > max_value:
        return default
    return parsed


def _parse_float(
    raw: str | None,
    default: float,
    *,
    min_value: float,
    max_value: float | None = None,
) -> float:
    if raw is None or raw.strip() == "":
        return default
    try:
        parsed = float(raw.strip())
    except ValueError:
        return default
    if not math.isfinite(parsed) or parsed < min_value:
        return default
    if max_value is not None and parsed > max_value:
        return default
    return parsed


def load_config(
    env: Mapping[str, str] | None = None,
    env_file: Path | None = None,
) -> AppConfig:
    """加载配置：显式传入 env 时仅使用该字典叠加 env_file，否则读取进程环境。"""
    resolved_env_file = env_file if env_file is not None else Path(".env.local")
    merged: dict[str, str] = {}
    merged.update(parse_env_file(resolved_env_file))
    source_env = os.environ if env is None else env
    merged.update({k: v for k, v in source_env.items() if v is not None})

    static_raw = merged.get("STATIC_DIR", "").strip()
    data_raw = merged.get("DATA_DIR", "").strip() or "./data"
    host_raw = merged.get("HOST", "").strip() or "0.0.0.0"

    return AppConfig(
        data_dir=Path(data_raw),
        host=host_raw,
        port=_parse_int(merged.get("PORT"), 8080, min_value=1, max_value=65535),
        static_dir=Path(static_raw) if static_raw else None,
        ai_base_url=merged.get("AI_BASE_URL", "").strip(),
        ai_api_key=merged.get("AI_API_KEY", "").strip(),
        ai_model=merged.get("AI_MODEL", "").strip(),
        ai_vision_model=merged.get("AI_VISION_MODEL", "").strip(),
        ai_timeout_seconds=_parse_float(
            merged.get("AI_TIMEOUT_SECONDS"),
            90.0,
            min_value=5.0,
            max_value=600.0,
        ),
        ai_max_pdf_pages=_parse_int(merged.get("AI_MAX_PDF_PAGES"), 12, min_value=1, max_value=100),
    )
