"""config 模块单元测试。"""

from pathlib import Path

from family_doctor.config import load_config


def test_load_config_defaults_without_host_env(tmp_path: Path) -> None:
    cfg = load_config(env={}, env_file=tmp_path / "missing.env")
    assert cfg.data_dir == Path("./data")
    assert cfg.host == "0.0.0.0"
    assert cfg.port == 8080
    assert cfg.static_dir is None
    assert cfg.ai_base_url == ""
    assert cfg.ai_api_key == ""
    assert cfg.ai_model == ""
    assert cfg.ai_vision_model == ""
    assert cfg.ai_timeout_seconds == 90.0
    assert cfg.ai_max_pdf_pages == 12


def test_load_config_reads_env_file_and_env_overrides(tmp_path: Path) -> None:
    env_file = tmp_path / ".env.local"
    env_file.write_text(
        "\n".join(
            [
                "# 注释行",
                "DATA_DIR=/srv/family-data",
                "PORT=9090",
                "AI_BASE_URL='https://example.com/v1'",
                'AI_API_KEY="sk-file-key"',
                "AI_MODEL=qwen-plus",
                "AI_VISION_MODEL=qwen-vl-max",
                "AI_TIMEOUT_SECONDS=120",
                "AI_MAX_PDF_PAGES=20",
                "STATIC_DIR=/srv/dist",
            ]
        ),
        encoding="utf-8",
    )

    cfg = load_config(
        env={
            "PORT": "8181",
            "AI_API_KEY": "sk-env-override",
        },
        env_file=env_file,
    )
    assert cfg.data_dir == Path("/srv/family-data")
    assert cfg.port == 8181
    assert cfg.static_dir == Path("/srv/dist")
    assert cfg.ai_base_url == "https://example.com/v1"
    assert cfg.ai_api_key == "sk-env-override"
    assert cfg.ai_model == "qwen-plus"
    assert cfg.ai_vision_model == "qwen-vl-max"
    assert cfg.ai_timeout_seconds == 120.0
    assert cfg.ai_max_pdf_pages == 20


def test_load_config_invalid_numeric_values_fallback(tmp_path: Path) -> None:
    cfg = load_config(
        env={
            "PORT": "not-a-number",
            "AI_TIMEOUT_SECONDS": "-5",
            "AI_MAX_PDF_PAGES": "0",
        },
        env_file=tmp_path / "missing.env",
    )
    assert cfg.port == 8080
    assert cfg.ai_timeout_seconds == 90.0
    assert cfg.ai_max_pdf_pages == 12

    cfg_port_oob = load_config(
        env={"PORT": "99999"},
        env_file=tmp_path / "missing.env",
    )
    assert cfg_port_oob.port == 8080
