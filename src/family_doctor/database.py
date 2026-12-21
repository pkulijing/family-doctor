"""SQLite 数据库管理：WAL 模式、自动建表迁移与热备份。"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

_MIGRATIONS: tuple[tuple[int, str], ...] = (
    (
        1,
        """
        CREATE TABLE IF NOT EXISTS members (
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

        CREATE TABLE IF NOT EXISTS medical_records (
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

        CREATE TABLE IF NOT EXISTS checkup_indicators (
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

        CREATE TABLE IF NOT EXISTS symptom_logs (
            id TEXT PRIMARY KEY,
            member_id TEXT NOT NULL REFERENCES members(id) ON DELETE CASCADE,
            symptom TEXT NOT NULL,
            severity INTEGER CHECK (severity BETWEEN 1 AND 10),
            body_parts TEXT NOT NULL DEFAULT '[]',
            description TEXT,
            triggers TEXT,
            relief_methods TEXT,
            logged_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
            created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
        );

        CREATE TABLE IF NOT EXISTS medications (
            id TEXT PRIMARY KEY,
            member_id TEXT NOT NULL REFERENCES members(id) ON DELETE CASCADE,
            record_id TEXT REFERENCES medical_records(id) ON DELETE SET NULL,
            name TEXT NOT NULL,
            dosage TEXT,
            frequency TEXT,
            start_date TEXT,
            end_date TEXT,
            notes TEXT,
            is_active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
        );

        CREATE TABLE IF NOT EXISTS app_settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL,
            updated_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
        );

        CREATE INDEX IF NOT EXISTS idx_records_member_date
            ON medical_records(member_id, visit_date DESC, created_at DESC);
        CREATE INDEX IF NOT EXISTS idx_records_type
            ON medical_records(type);
        CREATE INDEX IF NOT EXISTS idx_indicators_member_canonical
            ON checkup_indicators(member_id, canonical_name, measured_at);
        CREATE INDEX IF NOT EXISTS idx_indicators_record
            ON checkup_indicators(record_id);
        CREATE INDEX IF NOT EXISTS idx_indicators_member_status
            ON checkup_indicators(member_id, status);
        CREATE INDEX IF NOT EXISTS idx_symptoms_member_logged
            ON symptom_logs(member_id, logged_at DESC);
        CREATE INDEX IF NOT EXISTS idx_medications_member_active
            ON medications(member_id, is_active DESC, start_date DESC);
        """,
    ),
    (
        2,
        """
        CREATE TABLE IF NOT EXISTS import_batches (
            id TEXT PRIMARY KEY,
            status TEXT NOT NULL DEFAULT 'queued'
                CHECK (status IN ('queued', 'processing', 'completed')),
            merge_same_visit INTEGER NOT NULL DEFAULT 1,
            explicit_member_id TEXT REFERENCES members(id) ON DELETE SET NULL,
            total_count INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
            updated_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
        );

        CREATE TABLE IF NOT EXISTS import_tasks (
            id TEXT PRIMARY KEY,
            batch_id TEXT NOT NULL REFERENCES import_batches(id) ON DELETE CASCADE,
            original_name TEXT NOT NULL,
            attachment_json TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending'
                CHECK (status IN ('pending', 'processing', 'completed', 'needs_member', 'failed')),
            record_id TEXT REFERENCES medical_records(id) ON DELETE SET NULL,
            merged_into_existing INTEGER NOT NULL DEFAULT 0,
            member_action TEXT,
            patient_name TEXT,
            patient_gender TEXT,
            parsed_json TEXT,
            warnings_json TEXT NOT NULL DEFAULT '[]',
            error_message TEXT,
            created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
            updated_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
        );

        CREATE INDEX IF NOT EXISTS idx_import_tasks_batch
            ON import_tasks(batch_id, created_at ASC);
        CREATE INDEX IF NOT EXISTS idx_import_tasks_status
            ON import_tasks(status, created_at ASC);
        """,
    ),
    (
        3,
        """
        CREATE TABLE checkup_indicators_v3 (
            id TEXT PRIMARY KEY,
            record_id TEXT NOT NULL REFERENCES medical_records(id) ON DELETE CASCADE,
            member_id TEXT NOT NULL REFERENCES members(id) ON DELETE CASCADE,
            category TEXT NOT NULL DEFAULT '其他',
            name TEXT NOT NULL,
            canonical_name TEXT NOT NULL,
            canonical_code TEXT,
            code TEXT,
            value_type TEXT NOT NULL DEFAULT 'numeric'
                CHECK (value_type IN ('numeric', 'semi_quant', 'text')),
            value_num REAL,
            value_text TEXT NOT NULL,
            unit TEXT,
            ref_low REAL,
            ref_high REAL,
            ref_range TEXT,
            status TEXT NOT NULL DEFAULT 'normal'
                CHECK (status IN ('normal', 'high', 'low', 'abnormal', 'not_done')),
            measured_at TEXT,
            notes TEXT,
            raw_category TEXT,
            raw_name TEXT,
            raw_value_text TEXT,
            raw_unit TEXT,
            raw_ref_range TEXT,
            source_group_id TEXT,
            created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
        );

        INSERT INTO checkup_indicators_v3 (
            id, record_id, member_id, category, name, canonical_name, canonical_code, code,
            value_type, value_num, value_text, unit, ref_low, ref_high, ref_range,
            status, measured_at, notes,
            raw_category, raw_name, raw_value_text, raw_unit, raw_ref_range, source_group_id,
            created_at
        )
        SELECT
            id, record_id, member_id, category, name, canonical_name, NULL, code,
            'numeric', value_num, value_text, unit, ref_low, ref_high, ref_range,
            status, measured_at, notes,
            category, name, value_text, unit, ref_range, NULL,
            created_at
        FROM checkup_indicators;

        DROP TABLE checkup_indicators;
        ALTER TABLE checkup_indicators_v3 RENAME TO checkup_indicators;

        CREATE INDEX IF NOT EXISTS idx_indicators_member_canonical
            ON checkup_indicators(member_id, canonical_name, measured_at);
        CREATE INDEX IF NOT EXISTS idx_indicators_record
            ON checkup_indicators(record_id);
        CREATE INDEX IF NOT EXISTS idx_indicators_member_status
            ON checkup_indicators(member_id, status);
        CREATE INDEX IF NOT EXISTS idx_indicators_source_group
            ON checkup_indicators(record_id, source_group_id);
        """,
    ),
)


class Database:
    """封装 SQLite 连接配置、自动迁移与一致性热备份。"""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path, timeout=30.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA journal_mode = WAL")
            conn.execute("PRAGMA foreign_keys = ON")
            conn.execute("PRAGMA busy_timeout = 30000")
            yield conn
        except Exception:
            if conn.in_transaction:
                conn.rollback()
            raise
        finally:
            conn.close()

    def initialize(self) -> None:
        """幂等执行数据库 schema 迁移（使用 BEGIN IMMEDIATE 避免并发冷启动冲突）。"""
        with self.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    version INTEGER PRIMARY KEY,
                    applied_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
                )
                """
            )
            applied = {
                int(row["version"])
                for row in conn.execute("SELECT version FROM schema_migrations").fetchall()
            }
            for version, sql in _MIGRATIONS:
                if version in applied:
                    continue
                for statement in sql.split(";"):
                    stmt = statement.strip()
                    if stmt:
                        conn.execute(stmt)
                conn.execute(
                    "INSERT INTO schema_migrations (version) VALUES (?)",
                    (version,),
                )
            conn.commit()

    def backup_to(self, target_path: Path) -> None:
        """通过 SQLite VACUUM INTO 生成一致性热备份文件。"""
        target_path.parent.mkdir(parents=True, exist_ok=True)
        if target_path.exists():
            target_path.unlink()
        with self.connect() as conn:
            conn.execute("VACUUM INTO ?", (str(target_path),))

    def checkpoint(self) -> None:
        """将 WAL 日志刷回主库文件，便于容器优雅退出时安全落盘。"""
        with self.connect() as conn:
            conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")

    def ping(self) -> bool:
        with self.connect() as conn:
            row = conn.execute("SELECT 1").fetchone()
            return row is not None and row[0] == 1
