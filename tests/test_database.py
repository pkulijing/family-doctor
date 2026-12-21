"""database 与 settings_service 单元测试。"""

import sqlite3
from pathlib import Path

from fastapi.testclient import TestClient

from family_doctor.app import create_app
from family_doctor.config import load_config
from family_doctor.database import Database
from family_doctor.services.settings_service import SettingsService


def test_database_initializes_tables_and_foreign_keys(tmp_path: Path) -> None:
    db = Database(tmp_path / "family-doctor.db")
    db.initialize()

    with db.connect() as conn:
        tables = {
            row["name"]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }
        assert {
            "schema_migrations",
            "members",
            "medical_records",
            "checkup_indicators",
            "symptom_logs",
            "medications",
            "app_settings",
        }.issubset(tables)

        fk_on = conn.execute("PRAGMA foreign_keys").fetchone()[0]
        assert fk_on == 1
        journal = conn.execute("PRAGMA journal_mode").fetchone()[0]
        assert journal.lower() == "wal"

        # 重复初始化幂等
    db.initialize()


def test_database_vacuum_into_backup_is_readable(tmp_path: Path) -> None:
    db = Database(tmp_path / "main.db")
    db.initialize()
    with db.connect() as conn:
        conn.execute(
            "INSERT INTO members (id, name, relation) VALUES (?, ?, ?)",
            ("m1", "张三", "本人"),
        )
        conn.commit()

    backup_path = tmp_path / "backup.db"
    db.backup_to(backup_path)
    assert backup_path.exists()

    with sqlite3.connect(backup_path) as bconn:
        row = bconn.execute("SELECT name FROM members WHERE id='m1'").fetchone()
        assert row == ("张三",)


def test_settings_service_masks_and_preserves_api_key(tmp_path: Path) -> None:
    db = Database(tmp_path / "settings.db")
    db.initialize()
    cfg = load_config(
        env={
            "AI_BASE_URL": "https://env.example/v1",
            "AI_API_KEY": "sk-env-1234567890",
            "AI_MODEL": "env-model",
        },
        env_file=tmp_path / "none.env",
    )
    svc = SettingsService(db, cfg)

    pub = svc.get_ai_settings_public()
    assert pub["base_url"] == "https://env.example/v1"
    assert pub["has_api_key"] is True
    assert "1234567890" not in pub["api_key_masked"]
    assert pub["api_key_masked"].startswith("sk-")

    # 传空字符串或掩码不会覆盖已有密钥
    svc.update_ai_settings(
        base_url="https://db.example/v1",
        api_key=pub["api_key_masked"],
        model="db-model",
        vision_model="db-vision",
        timeout_seconds=60,
        max_pdf_pages=10,
        clear_api_key=False,
    )
    runtime = svc.get_ai_runtime_config()
    assert runtime.base_url == "https://db.example/v1"
    assert runtime.api_key == "sk-env-1234567890"
    assert runtime.model == "db-model"
    assert runtime.vision_model == "db-vision"

    # clear_api_key=True 明确清空 DB 中的覆盖（若 env 也有，标记清空）
    svc.update_ai_settings(
        base_url="https://db.example/v1",
        api_key="",
        model="db-model",
        vision_model="",
        timeout_seconds=60,
        max_pdf_pages=10,
        clear_api_key=True,
    )
    assert svc.get_ai_runtime_config().api_key == ""
    assert svc.get_ai_settings_public()["has_api_key"] is False


def test_database_checkpoint_and_app_lifespan_shutdown(tmp_path: Path) -> None:
    db_path = tmp_path / "family-doctor.db"
    db = Database(db_path)
    db.initialize()
    with db.connect() as conn:
        conn.execute(
            "INSERT INTO members (id, name, relation) VALUES (?, ?, ?)",
            ("m-wal", "李四", "配偶"),
        )
        conn.commit()

    db.checkpoint()
    with sqlite3.connect(db_path) as raw_conn:
        row = raw_conn.execute("SELECT name FROM members WHERE id='m-wal'").fetchone()
        assert row == ("李四",)

    cfg = load_config(
        env={"DATA_DIR": str(tmp_path)},
        env_file=tmp_path / "none.env",
    )
    with TestClient(create_app(cfg)) as client:
        resp = client.get("/api/health")
        assert resp.status_code == 200
        assert resp.json()["db_ok"] is True


def test_database_migrates_v2_indicators_to_v3_and_backfills_raw(tmp_path: Path) -> None:
    db_path = tmp_path / "legacy-v2.db"
    with sqlite3.connect(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE schema_migrations (
                version INTEGER PRIMARY KEY,
                applied_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
            );
            INSERT INTO schema_migrations (version) VALUES (1), (2);
            CREATE TABLE members (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                relation TEXT,
                gender TEXT CHECK (gender IN ('male', 'female')),
                birthday TEXT,
                blood_type TEXT,
                allergies TEXT,
                chronic_diseases TEXT,
                avatar TEXT,
                created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
                updated_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
            );
            CREATE TABLE medical_records (
                id TEXT PRIMARY KEY,
                member_id TEXT NOT NULL REFERENCES members(id) ON DELETE CASCADE,
                type TEXT NOT NULL CHECK (type IN ('prescription', 'examination', 'diagnosis', 'report', 'symptom')),
                title TEXT,
                hospital TEXT,
                department TEXT,
                doctor TEXT,
                visit_date TEXT,
                content TEXT,
                ai_summary TEXT,
                ocr_raw TEXT,
                attachments TEXT NOT NULL DEFAULT '[]',
                tags TEXT NOT NULL DEFAULT '[]',
                created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
                updated_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
            );
            CREATE TABLE checkup_indicators (
                id TEXT PRIMARY KEY,
                record_id TEXT NOT NULL REFERENCES medical_records(id) ON DELETE CASCADE,
                member_id TEXT NOT NULL REFERENCES members(id) ON DELETE CASCADE,
                category TEXT NOT NULL DEFAULT '其他',
                name TEXT NOT NULL,
                canonical_name TEXT NOT NULL,
                code TEXT,
                value_num REAL,
                value_text TEXT NOT NULL,
                unit TEXT,
                ref_low REAL,
                ref_high REAL,
                ref_range TEXT,
                status TEXT NOT NULL DEFAULT 'normal' CHECK (status IN ('normal', 'high', 'low', 'abnormal')),
                measured_at TEXT,
                notes TEXT,
                created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
            );
            INSERT INTO members (id, name, gender) VALUES ('m1', '张三', 'male');
            INSERT INTO medical_records (id, member_id, type, title) VALUES ('r1', 'm1', 'report', '旧报告');
            INSERT INTO checkup_indicators (
                id, record_id, member_id, category, name, canonical_name, code,
                value_num, value_text, unit, ref_low, ref_high, ref_range, status, measured_at
            ) VALUES (
                'i1', 'r1', 'm1', '血常规', '血小板计数', '血小板计数 (PLT)', 'PLT',
                203.0, '203', '10^9/L', -350.0, 125.0, '125--350', 'high', '2025-11-27'
            );
            """
        )
        conn.commit()

    db = Database(db_path)
    db.initialize()
    # 再次执行确保幂等
    db.initialize()

    with db.connect() as conn:
        row = conn.execute("SELECT * FROM checkup_indicators WHERE id = 'i1'").fetchone()
        assert row is not None
        assert row["raw_category"] == "血常规"
        assert row["raw_name"] == "血小板计数"
        assert row["raw_value_text"] == "203"
        assert row["raw_unit"] == "10^9/L"
        assert row["raw_ref_range"] == "125--350"
        assert row["value_type"] == "numeric"

        # 确认支持 not_done 状态写入
        conn.execute(
            """
            INSERT INTO checkup_indicators (
                id, record_id, member_id, category, name, canonical_name,
                value_type, value_text, status
            ) VALUES ('i2', 'r1', 'm1', '眼科检查', '右眼裸眼视力', '右眼裸眼视力', 'numeric', '免做', 'not_done')
            """
        )
        conn.commit()
        assert (
            conn.execute("SELECT status FROM checkup_indicators WHERE id = 'i2'").fetchone()[0]
            == "not_done"
        )
