"""CRUD operations for the screenshots database."""

from __future__ import annotations

import sqlite3
import threading
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from screend.database.models import init_database
from screend.logging_config import get_logger

logger = get_logger("database.repository")


@dataclass
class ScreenshotRecord:
    """A screenshot record from the database."""
    id: int
    original_name: str
    renamed_name: str
    original_path: str
    current_path: str
    category: str
    summary: str | None
    app: str | None
    project: str | None
    ocr_text: str | None
    ocr_confidence: float | None
    file_size: int | None
    width: int | None
    height: int | None
    file_hash: str | None
    tags: list[str]
    processed_at: str | None
    created_at: str
    updated_at: str | None

    @classmethod
    def from_row(cls, row: sqlite3.Row, tags: list[str] | None = None) -> ScreenshotRecord:
        # Support both explicit tags and denormalized tags_text
        if tags is None:
            tags_text = row["tags_text"] if "tags_text" in row.keys() else ""
            tags = [t.strip() for t in (tags_text or "").split(",") if t.strip()]

        return cls(
            id=row["id"],
            original_name=row["original_name"],
            renamed_name=row["renamed_name"],
            original_path=row["original_path"],
            current_path=row["current_path"],
            category=row["category"],
            summary=row["summary"],
            app=row["app"],
            project=row["project"],
            ocr_text=row["ocr_text"],
            ocr_confidence=row["ocr_confidence"],
            file_size=row["file_size"],
            width=row["width"],
            height=row["height"],
            file_hash=row["file_hash"],
            tags=tags,
            processed_at=row["processed_at"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "original_name": self.original_name,
            "renamed_name": self.renamed_name,
            "original_path": self.original_path,
            "current_path": self.current_path,
            "category": self.category,
            "summary": self.summary,
            "app": self.app,
            "project": self.project,
            "ocr_text": self.ocr_text,
            "ocr_confidence": self.ocr_confidence,
            "file_size": self.file_size,
            "tags": self.tags,
            "processed_at": self.processed_at,
            "created_at": self.created_at,
        }


class ScreenshotRepository:
    """Thread-safe CRUD operations for the screenshots database."""

    def __init__(self, db_path: Path) -> None:
        self._db_path = db_path
        self._conn = init_database(db_path)
        self._lock = threading.Lock()

    def insert(
        self,
        original_name: str,
        renamed_name: str,
        original_path: str,
        current_path: str,
        category: str = "uncategorized",
        summary: str | None = None,
        app: str | None = None,
        project: str | None = None,
        ocr_text: str | None = None,
        ocr_confidence: float | None = None,
        ai_raw_response: str | None = None,
        ai_used: bool = False,
        file_size: int | None = None,
        width: int | None = None,
        height: int | None = None,
        file_hash: str | None = None,
        tags: list[str] | None = None,
        created_at: datetime | None = None,
    ) -> int:
        """Insert a new screenshot record. Returns the new row ID."""
        created = created_at or datetime.now()
        tags_text = ",".join(t.strip().lower() for t in (tags or []) if t.strip())

        with self._lock:
            cursor = self._conn.execute(
                """INSERT INTO screenshots (
                    original_name, renamed_name, original_path, current_path,
                    category, summary, app, project, ocr_text, ocr_confidence,
                    ai_raw_response, ai_used, file_size, width, height, file_hash,
                    tags_text, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    original_name, renamed_name, original_path, current_path,
                    category, summary, app, project, ocr_text, ocr_confidence,
                    ai_raw_response, int(ai_used), file_size, width, height, file_hash,
                    tags_text, created.isoformat(),
                ),
            )
            screenshot_id = cursor.lastrowid

            # Insert tags (many-to-many for tag-based queries)
            if tags:
                for tag in tags:
                    tag = tag.strip().lower()
                    if not tag:
                        continue
                    self._conn.execute(
                        "INSERT OR IGNORE INTO tags (name) VALUES (?)", (tag,)
                    )
                    self._conn.execute(
                        """INSERT OR IGNORE INTO screenshot_tags (screenshot_id, tag_id)
                        VALUES (?, (SELECT id FROM tags WHERE name = ?))""",
                        (screenshot_id, tag),
                    )

            self._conn.commit()
            logger.info("Inserted screenshot #%d: %s", screenshot_id, renamed_name)
            return screenshot_id

    def get_by_id(self, screenshot_id: int) -> ScreenshotRecord | None:
        """Get a screenshot by ID."""
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM screenshots WHERE id = ?", (screenshot_id,)
            ).fetchone()
            if row is None:
                return None
            return ScreenshotRecord.from_row(row)

    def get_by_hash(self, file_hash: str) -> ScreenshotRecord | None:
        """Get a screenshot by file hash (duplicate detection)."""
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM screenshots WHERE file_hash = ?", (file_hash,)
            ).fetchone()
            if row is None:
                return None
            return ScreenshotRecord.from_row(row)

    def get_recent(self, limit: int = 20) -> list[ScreenshotRecord]:
        """Get most recent screenshots."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM screenshots ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
            return [ScreenshotRecord.from_row(row) for row in rows]

    def get_all_count(self) -> int:
        """Get total screenshot count."""
        with self._lock:
            row = self._conn.execute("SELECT COUNT(*) as cnt FROM screenshots").fetchone()
            return row["cnt"]

    def get_stats(self) -> dict[str, Any]:
        """Get aggregate statistics."""
        with self._lock:
            total = self._conn.execute("SELECT COUNT(*) as c FROM screenshots").fetchone()["c"]
            by_category = {
                row["category"]: row["c"]
                for row in self._conn.execute(
                    "SELECT category, COUNT(*) as c FROM screenshots GROUP BY category ORDER BY c DESC"
                ).fetchall()
            }
            by_app = {
                row["app"]: row["c"]
                for row in self._conn.execute(
                    "SELECT app, COUNT(*) as c FROM screenshots WHERE app IS NOT NULL GROUP BY app ORDER BY c DESC LIMIT 10"
                ).fetchall()
            }
            return {"total": total, "by_category": by_category, "by_app": by_app}

    def update(self, screenshot_id: int, **kwargs: Any) -> bool:
        """Update specific fields of a screenshot."""
        if not kwargs:
            return False
        allowed = {
            "renamed_name", "current_path", "category", "summary", "app",
            "project", "ocr_text", "ocr_confidence", "ai_raw_response", "tags_text",
        }
        fields = {k: v for k, v in kwargs.items() if k in allowed}
        if not fields:
            return False

        fields["updated_at"] = datetime.now().isoformat()
        set_clause = ", ".join(f"{k} = ?" for k in fields)
        values = list(fields.values()) + [screenshot_id]

        with self._lock:
            self._conn.execute(
                f"UPDATE screenshots SET {set_clause} WHERE id = ?", values
            )
            self._conn.commit()
        return True

    def delete(self, screenshot_id: int) -> bool:
        """Delete a screenshot record."""
        with self._lock:
            cursor = self._conn.execute(
                "DELETE FROM screenshots WHERE id = ?", (screenshot_id,)
            )
            self._conn.commit()
            return cursor.rowcount > 0

    def close(self) -> None:
        """Close database connection."""
        self._conn.close()
