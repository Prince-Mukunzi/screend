"""Search engine using FTS5 full-text search with BM25 ranking."""

from __future__ import annotations

import sqlite3
import threading
from dataclasses import dataclass

from screend.database.repository import ScreenshotRecord
from screend.logging_config import get_logger

logger = get_logger("database.search")


@dataclass
class SearchResult:
    """A search result with relevance score."""
    screenshot: ScreenshotRecord
    score: float
    match_source: str  # "fts" or "exact"


class SearchEngine:
    """FTS5-based search across the screenshots database.

    Uses SQLite FTS5 with porter stemming for fast, deterministic search.
    No in-memory fuzzy scanning — all search is index-backed.
    """

    def __init__(self, conn: sqlite3.Connection, lock: threading.Lock) -> None:
        self._conn = conn
        self._lock = lock

    def search(self, query: str, limit: int = 20) -> list[SearchResult]:
        """Full-text search using FTS5 with BM25 ranking.

        Falls back to LIKE search if FTS query syntax is invalid.
        """
        if not query.strip():
            return []

        # Try FTS5 first
        results = self._fts_search(query, limit=limit)
        if results:
            return results

        # Fallback: LIKE search for partial matches
        return self._like_search(query, limit=limit)

    def _fts_search(self, query: str, limit: int = 20) -> list[SearchResult]:
        """Full-text search using SQLite FTS5 with BM25 ranking."""
        try:
            with self._lock:
                rows = self._conn.execute(
                    """SELECT s.*, bm25(screenshots_fts) as rank
                    FROM screenshots_fts fts
                    JOIN screenshots s ON s.id = fts.rowid
                    WHERE screenshots_fts MATCH ?
                    ORDER BY rank
                    LIMIT ?""",
                    (query, limit),
                ).fetchall()

            results = []
            for row in rows:
                record = ScreenshotRecord.from_row(row)
                # BM25 returns negative scores (lower = better), normalize
                score = max(0, 1.0 + float(row["rank"]) * 0.1)
                results.append(SearchResult(screenshot=record, score=score, match_source="fts"))
            return results
        except Exception as e:
            logger.warning("FTS search failed: %s", e)
            return []

    def _like_search(self, query: str, limit: int = 20) -> list[SearchResult]:
        """Fallback LIKE search for when FTS query syntax fails."""
        pattern = f"%{query}%"
        try:
            with self._lock:
                rows = self._conn.execute(
                    """SELECT * FROM screenshots
                    WHERE renamed_name LIKE ? OR summary LIKE ? OR ocr_text LIKE ?
                        OR app LIKE ? OR tags_text LIKE ?
                    ORDER BY created_at DESC LIMIT ?""",
                    (pattern, pattern, pattern, pattern, pattern, limit),
                ).fetchall()

            return [
                SearchResult(
                    screenshot=ScreenshotRecord.from_row(row),
                    score=0.5,
                    match_source="exact",
                )
                for row in rows
            ]
        except Exception as e:
            logger.warning("LIKE search failed: %s", e)
            return []

    def search_by_tag(self, tag: str, limit: int = 20) -> list[ScreenshotRecord]:
        """Search screenshots by tag name."""
        with self._lock:
            rows = self._conn.execute(
                """SELECT s.* FROM screenshots s
                JOIN screenshot_tags st ON s.id = st.screenshot_id
                JOIN tags t ON t.id = st.tag_id
                WHERE t.name = ?
                ORDER BY s.created_at DESC LIMIT ?""",
                (tag.lower(), limit),
            ).fetchall()
            return [ScreenshotRecord.from_row(row) for row in rows]
