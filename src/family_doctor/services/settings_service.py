"""系统设置服务：网页配置覆盖环境变量默认值，API Key 始终脱敏返回。"""

from __future__ import annotations

import math
from typing import Any

from family_doctor.config import AppConfig
from family_doctor.database import Database
from family_doctor.services.ai_parser import AIRuntimeConfig

_KEY_BASE_URL = "ai.base_url"
_KEY_API_KEY = "ai.api_key"
_KEY_MODEL = "ai.model"
_KEY_VISION_MODEL = "ai.vision_model"
_KEY_TIMEOUT = "ai.timeout_seconds"
_KEY_MAX_PAGES = "ai.max_pdf_pages"


def mask_api_key(api_key: str) -> str:
    """对 API Key 脱敏，仅保留前 3 位与后 4 位。"""
    key = api_key.strip()
    if not key:
        return ""
    if len(key) <= 7:
        return "*" * len(key)
    return f"{key[:3]}****{key[-4:]}"


class SettingsService:
    """读写 app_settings 并与 AppConfig 环境变量默认值合并。"""

    def __init__(self, db: Database, config: AppConfig) -> None:
        self.db = db
        self.config = config

    def _read_all(self) -> dict[str, str]:
        with self.db.connect() as conn:
            rows = conn.execute("SELECT key, value FROM app_settings").fetchall()
        return {row["key"]: row["value"] for row in rows}

    def get_ai_runtime_config(self) -> AIRuntimeConfig:
        stored = self._read_all()

        base_url = stored.get(_KEY_BASE_URL, self.config.ai_base_url).strip()
        api_key = stored.get(_KEY_API_KEY, self.config.ai_api_key).strip()
        model = stored.get(_KEY_MODEL, self.config.ai_model).strip()
        vision_model = stored.get(_KEY_VISION_MODEL, self.config.ai_vision_model).strip()

        timeout_raw = stored.get(_KEY_TIMEOUT)
        try:
            timeout_seconds = (
                float(timeout_raw) if timeout_raw is not None else self.config.ai_timeout_seconds
            )
        except ValueError:
            timeout_seconds = self.config.ai_timeout_seconds
        if not math.isfinite(timeout_seconds) or timeout_seconds < 5.0 or timeout_seconds > 600.0:
            timeout_seconds = self.config.ai_timeout_seconds

        pages_raw = stored.get(_KEY_MAX_PAGES)
        try:
            max_pdf_pages = (
                int(pages_raw) if pages_raw is not None else self.config.ai_max_pdf_pages
            )
        except ValueError:
            max_pdf_pages = self.config.ai_max_pdf_pages
        if max_pdf_pages < 1:
            max_pdf_pages = self.config.ai_max_pdf_pages

        return AIRuntimeConfig(
            base_url=base_url,
            api_key=api_key,
            model=model,
            vision_model=vision_model,
            timeout_seconds=timeout_seconds,
            max_pdf_pages=max_pdf_pages,
        )

    def get_ai_settings_public(self) -> dict[str, Any]:
        runtime = self.get_ai_runtime_config()
        return {
            "base_url": runtime.base_url,
            "model": runtime.model,
            "vision_model": runtime.vision_model,
            "timeout_seconds": runtime.timeout_seconds,
            "max_pdf_pages": runtime.max_pdf_pages,
            "has_api_key": bool(runtime.api_key),
            "api_key_masked": mask_api_key(runtime.api_key),
            "configured": bool(runtime.base_url and runtime.model and runtime.api_key),
        }

    def update_ai_settings(
        self,
        *,
        base_url: str,
        api_key: str | None,
        model: str,
        vision_model: str,
        timeout_seconds: float,
        max_pdf_pages: int,
        clear_api_key: bool = False,
    ) -> dict[str, Any]:
        resolved_timeout = float(timeout_seconds)
        if not math.isfinite(resolved_timeout):
            resolved_timeout = self.config.ai_timeout_seconds
        resolved_timeout = min(600.0, max(5.0, resolved_timeout))

        pairs: dict[str, str] = {
            _KEY_BASE_URL: base_url.strip(),
            _KEY_MODEL: model.strip(),
            _KEY_VISION_MODEL: vision_model.strip(),
            _KEY_TIMEOUT: str(resolved_timeout),
            _KEY_MAX_PAGES: str(max(1, min(100, int(max_pdf_pages)))),
        }

        with self.db.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            rows = conn.execute("SELECT key, value FROM app_settings").fetchall()
            stored = {row["key"]: row["value"] for row in rows}
            current_key = stored.get(_KEY_API_KEY, self.config.ai_api_key).strip()
            current_masked = mask_api_key(current_key)

            if clear_api_key:
                # 显式写入空值以屏蔽环境变量默认值
                pairs[_KEY_API_KEY] = ""
            elif api_key is not None:
                incoming = api_key.strip()
                if incoming and incoming != current_masked:
                    if "****" in incoming:
                        raise ValueError("API Key 看起来是过期的脱敏占位符，请重新填写完整密钥")
                    pairs[_KEY_API_KEY] = incoming

            for key, value in pairs.items():
                conn.execute(
                    """
                    INSERT INTO app_settings (key, value, updated_at)
                    VALUES (?, ?, datetime('now', 'localtime'))
                    ON CONFLICT(key) DO UPDATE SET
                        value = excluded.value,
                        updated_at = datetime('now', 'localtime')
                    """,
                    (key, value),
                )
            conn.commit()

        return self.get_ai_settings_public()
