"""SQLite database schema and migration management."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from screend.logging_config import get_logger

logger = get_logger("database.models")

SCHEMA_VERSION = 2

SCHEMA_SQL = """
-- Core screenshots table
CREATE TABLE IF NOT EXISTS screenshots (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    original_name   TEXT NOT NULL,
    renamed_name    TEXT NOT NULL,
    original_path   TEXT NOT NULL,
    current_path    TEXT NOT NULL,
    category        TEXT NOT NULL DEFAULT 'uncategorized',
    summary         TEXT,
    app             TEXT,
    project         TEXT,
    ocr_text        TEXT,
    ocr_confidence  REAL,
    ai_raw_response TEXT,
    ai_used         INTEGER DEFAULT 0,
    file_size       INTEGER,
    width           INTEGER,
    height          INTEGER,
    file_hash       TEXT UNIQUE,
    tags_text       TEXT DEFAULT '',
    processed_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    created_at      TIMESTAMP NOT NULL,
    updated_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Tags many-to-many
CREATE TABLE IF NOT EXISTS tags (
    id   INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT UNIQUE NOT NULL
);

CREATE TABLE IF NOT EXISTS screenshot_tags (
    screenshot_id INTEGER REFERENCES screenshots(id) ON DELETE CASCADE,
    tag_id        INTEGER REFERENCES tags(id) ON DELETE CASCADE,
    PRIMARY KEY (screenshot_id, tag_id)
);

-- Full-text search with porter stemming
CREATE VIRTUAL TABLE IF NOT EXISTS screenshots_fts USING fts5(
    original_name,
    renamed_name,
    ocr_text,
    summary,
    app,
    project,
    tags_text,
    tokenize='porter unicode61',
    content=screenshots,
    content_rowid=id
);

-- FTS sync triggers
CREATE TRIGGER IF NOT EXISTS screenshots_ai AFTER INSERT ON screenshots BEGIN
    INSERT INTO screenshots_fts(rowid, original_name, renamed_name, ocr_text, summary, app, project, tags_text)
    VALUES (new.id, new.original_name, new.renamed_name, new.ocr_text, new.summary, new.app, new.project, new.tags_text);
END;

CREATE TRIGGER IF NOT EXISTS screenshots_ad AFTER DELETE ON screenshots BEGIN
    INSERT INTO screenshots_fts(screenshots_fts, rowid, original_name, renamed_name, ocr_text, summary, app, project, tags_text)
    VALUES ('delete', old.id, old.original_name, old.renamed_name, old.ocr_text, old.summary, old.app, old.project, old.tags_text);
END;

CREATE TRIGGER IF NOT EXISTS screenshots_au AFTER UPDATE ON screenshots BEGIN
    INSERT INTO screenshots_fts(screenshots_fts, rowid, original_name, renamed_name, ocr_text, summary, app, project, tags_text)
    VALUES ('delete', old.id, old.original_name, old.renamed_name, old.ocr_text, old.summary, old.app, old.project, old.tags_text);
    INSERT INTO screenshots_fts(rowid, original_name, renamed_name, ocr_text, summary, app, project, tags_text)
    VALUES (new.id, new.original_name, new.renamed_name, new.ocr_text, new.summary, new.app, new.project, new.tags_text);
END;

-- Performance indexes
CREATE INDEX IF NOT EXISTS idx_screenshots_category ON screenshots(category);
CREATE INDEX IF NOT EXISTS idx_screenshots_created ON screenshots(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_screenshots_app ON screenshots(app);
CREATE INDEX IF NOT EXISTS idx_screenshots_project ON screenshots(project);
CREATE INDEX IF NOT EXISTS idx_screenshots_hash ON screenshots(file_hash);
CREATE INDEX IF NOT EXISTS idx_tags_name ON tags(name);
"""


def init_database(db_path: Path) -> sqlite3.Connection:
    """Initialize the database, creating schema if needed.

    Args:
        db_path: Path to SQLite database file.

    Returns:
        Open database connection.
    """
    db_path.parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(str(db_path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=5000")

    # Check schema version
    current_version = conn.execute("PRAGMA user_version").fetchone()[0]

    if current_version < SCHEMA_VERSION:
        logger.info("Initializing database schema v%d at %s", SCHEMA_VERSION, db_path)
        conn.executescript(SCHEMA_SQL)
        conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        conn.commit()
        logger.info("Database schema initialized successfully")
    else:
        logger.debug("Database schema up to date (v%d)", current_version)

    return conn
