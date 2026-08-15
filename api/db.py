"""SQLite helpers and schema for the first research data layer."""

from __future__ import annotations

import sqlite3
import os
from pathlib import Path
from typing import Any, Iterable

from .auth import PRIMARY_ADMIN_EMAIL


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB_PATH = ROOT / "data" / "observatory.db"


SCHEMA = """
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS schema_meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS source_documents (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    provider TEXT NOT NULL,
    kind TEXT NOT NULL,
    url TEXT,
    license TEXT,
    local_path TEXT,
    sha256 TEXT,
    accessed_at TEXT,
    notes TEXT
);

CREATE TABLE IF NOT EXISTS terms (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    aliases_json TEXT NOT NULL DEFAULT '[]',
    category TEXT NOT NULL,
    system TEXT NOT NULL,
    definition TEXT NOT NULL,
    interpretation TEXT NOT NULL,
    source_id TEXT NOT NULL,
    FOREIGN KEY (source_id) REFERENCES source_documents(id)
);

CREATE TABLE IF NOT EXISTS solar_terms (
    ordinal INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    pinyin TEXT NOT NULL,
    season TEXT NOT NULL,
    month INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS calendar_rows (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_id TEXT NOT NULL,
    gregorian_date TEXT NOT NULL,
    ganzhi_year TEXT NOT NULL,
    zodiac TEXT NOT NULL,
    lunar_month TEXT NOT NULL,
    lunar_day TEXT NOT NULL,
    weekday TEXT NOT NULL DEFAULT '',
    solar_term TEXT NOT NULL DEFAULT '',
    is_leap_month INTEGER NOT NULL DEFAULT 0,
    year_boundary TEXT NOT NULL DEFAULT '',
    UNIQUE (source_id, gregorian_date),
    FOREIGN KEY (source_id) REFERENCES source_documents(id)
);

CREATE TABLE IF NOT EXISTS content_tracks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    stage TEXT NOT NULL,
    status TEXT NOT NULL,
    description TEXT NOT NULL,
    next_action TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS chart_examples (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    description TEXT NOT NULL,
    input_json TEXT NOT NULL,
    chart_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS knowledge_schools (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    domain TEXT NOT NULL,
    description TEXT NOT NULL,
    focus_json TEXT NOT NULL DEFAULT '[]',
    cautions_json TEXT NOT NULL DEFAULT '[]',
    default_weight REAL NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'curated'
);

CREATE TABLE IF NOT EXISTS knowledge_rules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT NOT NULL UNIQUE,
    school_id TEXT NOT NULL,
    title TEXT NOT NULL,
    summary TEXT NOT NULL,
    procedure_json TEXT NOT NULL DEFAULT '[]',
    source_id TEXT NOT NULL,
    evidence_grade TEXT NOT NULL,
    review_status TEXT NOT NULL,
    tags_json TEXT NOT NULL DEFAULT '[]',
    FOREIGN KEY (school_id) REFERENCES knowledge_schools(id),
    FOREIGN KEY (source_id) REFERENCES source_documents(id)
);

CREATE TABLE IF NOT EXISTS ai_prompt_templates (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT NOT NULL UNIQUE,
    version TEXT NOT NULL,
    system_prompt TEXT NOT NULL,
    output_schema_json TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'active',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT NOT NULL UNIQUE COLLATE NOCASE,
    username TEXT,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'user',
    status TEXT NOT NULL DEFAULT 'active',
    ai_analysis_enabled INTEGER NOT NULL DEFAULT 1,
    suspension_reason_code TEXT NOT NULL DEFAULT '',
    suspension_reason TEXT NOT NULL DEFAULT '',
    suspended_at TEXT,
    suspended_by INTEGER,
    created_at TEXT NOT NULL,
    last_login_at TEXT
);

CREATE TABLE IF NOT EXISTS ai_provider_configs (
    user_id INTEGER PRIMARY KEY,
    provider TEXT NOT NULL DEFAULT 'openai-compatible',
    base_url TEXT NOT NULL,
    model TEXT NOT NULL,
    api_key_encrypted TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS auth_sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    token_hash TEXT NOT NULL UNIQUE,
    user_id INTEGER NOT NULL,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    last_seen_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS chart_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    guest_token_hash TEXT,
    created_at TEXT NOT NULL,
    input_json TEXT NOT NULL,
    chart_json TEXT NOT NULL,
    source TEXT NOT NULL DEFAULT 'chart',
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    CHECK ((user_id IS NOT NULL) OR (guest_token_hash IS NOT NULL))
);

CREATE TABLE IF NOT EXISTS ai_analyses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    history_id INTEGER NOT NULL,
    user_id INTEGER,
    guest_token_hash TEXT,
    model TEXT NOT NULL,
    prompt_version TEXT NOT NULL,
    -- Retained only for backward-compatible writes to databases created
    -- before the direct-analysis contract migration. New code always stores
    -- an empty object here and uses analysis_contract_json instead.
    school_weights_json TEXT NOT NULL DEFAULT '{}',
    analysis_contract_json TEXT NOT NULL,
    request_json TEXT NOT NULL,
    response_json TEXT,
    raw_text TEXT,
    prompt_tokens INTEGER,
    completion_tokens INTEGER,
    total_tokens INTEGER,
    status TEXT NOT NULL,
    error TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (history_id) REFERENCES chart_history(id),
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS reference_documents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_id TEXT NOT NULL,
    external_id TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    source_url TEXT NOT NULL,
    license TEXT NOT NULL,
    content_sha256 TEXT NOT NULL,
    fetched_at TEXT NOT NULL,
    text TEXT NOT NULL,
    metadata_json TEXT NOT NULL DEFAULT '{}',
    FOREIGN KEY (source_id) REFERENCES source_documents(id)
);

CREATE TABLE IF NOT EXISTS reference_chunks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    document_id INTEGER NOT NULL,
    ordinal INTEGER NOT NULL,
    heading TEXT NOT NULL DEFAULT '',
    text TEXT NOT NULL,
    embedding_json TEXT NOT NULL DEFAULT '[]',
    embedding_model TEXT NOT NULL DEFAULT '',
    metadata_json TEXT NOT NULL DEFAULT '{}',
    UNIQUE (document_id, ordinal),
    FOREIGN KEY (document_id) REFERENCES reference_documents(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_terms_category ON terms(category);
CREATE INDEX IF NOT EXISTS idx_terms_system ON terms(system);
CREATE INDEX IF NOT EXISTS idx_calendar_date ON calendar_rows(gregorian_date);
CREATE INDEX IF NOT EXISTS idx_calendar_source ON calendar_rows(source_id);
CREATE INDEX IF NOT EXISTS idx_rules_school ON knowledge_rules(school_id);
CREATE INDEX IF NOT EXISTS idx_history_user ON chart_history(user_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_history_guest ON chart_history(guest_token_hash, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_ai_history ON ai_analyses(history_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_reference_documents_source ON reference_documents(source_id);
CREATE INDEX IF NOT EXISTS idx_reference_chunks_document ON reference_chunks(document_id, ordinal);
CREATE INDEX IF NOT EXISTS idx_reference_chunks_embedding ON reference_chunks(embedding_model);
"""


def connect(path: Path | str = DEFAULT_DB_PATH) -> sqlite3.Connection:
    db_path = Path(path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(db_path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def initialize(connection: sqlite3.Connection) -> None:
    connection.executescript(SCHEMA)
    existing_columns = {
        row[1] for row in connection.execute("PRAGMA table_info(calendar_rows)").fetchall()
    }
    for name, definition in {
        "weekday": "TEXT NOT NULL DEFAULT ''",
        "solar_term": "TEXT NOT NULL DEFAULT ''",
        "is_leap_month": "INTEGER NOT NULL DEFAULT 0",
        "year_boundary": "TEXT NOT NULL DEFAULT ''",
    }.items():
        if name not in existing_columns:
            connection.execute(f"ALTER TABLE calendar_rows ADD COLUMN {name} {definition}")
    analysis_columns = {
        row[1] for row in connection.execute("PRAGMA table_info(ai_analyses)").fetchall()
    }
    # Before the direct-analysis design was finalized, this column was named
    # ``school_weights_json``. It held a request contract in pending rows, not
    # an actual model input. Keep the old column untouched for auditability,
    # add the correctly named column, and copy its existing values once.
    if "analysis_contract_json" not in analysis_columns:
        connection.execute(
            "ALTER TABLE ai_analyses ADD COLUMN analysis_contract_json TEXT NOT NULL DEFAULT '{}'"
        )
        if "school_weights_json" in analysis_columns:
            connection.execute(
                "UPDATE ai_analyses SET analysis_contract_json=school_weights_json "
                "WHERE analysis_contract_json='{}' AND school_weights_json IS NOT NULL"
            )
    user_columns = {
        row[1] for row in connection.execute("PRAGMA table_info(users)").fetchall()
    }
    for name, definition in {
        "username": "TEXT",
        "status": "TEXT NOT NULL DEFAULT 'active'",
        "ai_analysis_enabled": "INTEGER NOT NULL DEFAULT 1",
        "suspension_reason_code": "TEXT NOT NULL DEFAULT ''",
        "suspension_reason": "TEXT NOT NULL DEFAULT ''",
        "suspended_at": "TEXT",
        "suspended_by": "INTEGER",
    }.items():
        if name not in user_columns:
            connection.execute(f"ALTER TABLE users ADD COLUMN {name} {definition}")
    configured_admin = os.getenv("GUANXIANG_ADMIN_EMAIL", "").strip().lower()
    connection.execute(
        "UPDATE users SET role='admin' WHERE lower(email)=?",
        (PRIMARY_ADMIN_EMAIL,),
    )
    # Keep the hard-coded primary administrator as the single protected
    # administrator and repair stale suspension data on every initialization.
    connection.execute(
        """UPDATE users SET role='admin', status='active',
           suspension_reason_code='', suspension_reason='',
           suspended_at=NULL, suspended_by=NULL
           WHERE lower(email)=?""",
        (PRIMARY_ADMIN_EMAIL,),
    )
    if configured_admin:
        connection.execute(
            "UPDATE users SET role='admin' WHERE lower(email)=?",
            (configured_admin,),
        )
    connection.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_users_username_nocase "
        "ON users(username COLLATE NOCASE) WHERE username IS NOT NULL AND username <> ''"
    )
    connection.execute("CREATE INDEX IF NOT EXISTS idx_users_status ON users(status, created_at DESC)")
    connection.execute(
        "INSERT INTO schema_meta(key, value) VALUES (?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        ("schema_version", "6"),
    )
    connection.commit()


def fetch_all(
    connection: sqlite3.Connection, query: str, parameters: Iterable[Any] = ()
) -> list[sqlite3.Row]:
    return list(connection.execute(query, tuple(parameters)).fetchall())


def fetch_one(
    connection: sqlite3.Connection, query: str, parameters: Iterable[Any] = ()
) -> sqlite3.Row | None:
    return connection.execute(query, tuple(parameters)).fetchone()
