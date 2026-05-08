"""Lightweight local HTTP API for Raycast integration.

Uses stdlib http.server — no FastAPI, no uvicorn.
Serves only on 127.0.0.1 for local access.
"""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from screend.config import get_config
from screend.database.models import init_database
from screend.database.repository import ScreenshotRepository
from screend.database.search import SearchEngine
from screend.logging_config import get_logger

logger = get_logger("api")


def _json_response(handler: BaseHTTPRequestHandler, data: Any, status: int = 200) -> None:
    """Send a JSON response."""
    body = json.dumps(data, default=str).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json")
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)


def _error_response(handler: BaseHTTPRequestHandler, status: int, message: str) -> None:
    """Send a JSON error response."""
    _json_response(handler, {"error": message}, status)


class _APIHandler(BaseHTTPRequestHandler):
    """HTTP request handler for the screend local API."""

    # Shared state (set by create_server)
    repo: ScreenshotRepository
    search_engine: SearchEngine

    def log_message(self, format: str, *args: Any) -> None:
        """Suppress default stderr logging — we use our own logger."""
        logger.debug("API %s", format % args)

    def do_GET(self) -> None:
        """Handle GET requests."""
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/")
        params = parse_qs(parsed.query)

        try:
            if path == "/api/health":
                self._handle_health()
            elif path == "/api/screenshots/recent":
                limit = int(params.get("limit", ["20"])[0])
                self._handle_recent(min(limit, 100))
            elif path == "/api/screenshots/search":
                q = params.get("q", [""])[0]
                limit = int(params.get("limit", ["20"])[0])
                self._handle_search(q, min(limit, 100))
            elif path.startswith("/api/screenshots/") and path.count("/") == 3:
                screenshot_id = int(path.split("/")[-1])
                self._handle_get_screenshot(screenshot_id)
            elif path == "/api/stats":
                self._handle_stats()
            else:
                _error_response(self, 404, "Not found")
        except ValueError:
            _error_response(self, 400, "Invalid parameter")
        except Exception as e:
            logger.error("API error: %s", e, exc_info=True)
            _error_response(self, 500, str(e))

    def do_POST(self) -> None:
        """Handle POST requests."""
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/")

        try:
            if path == "/api/screenshots/ai-search":
                content_length = int(self.headers.get("Content-Length", 0))
                body = json.loads(self.rfile.read(content_length)) if content_length else {}
                self._handle_ai_search(body)
            elif path.endswith("/reprocess"):
                parts = path.split("/")
                screenshot_id = int(parts[-2])
                self._handle_reprocess(screenshot_id)
            else:
                _error_response(self, 404, "Not found")
        except (ValueError, json.JSONDecodeError):
            _error_response(self, 400, "Invalid request")
        except Exception as e:
            logger.error("API error: %s", e, exc_info=True)
            _error_response(self, 500, str(e))

    def _handle_health(self) -> None:
        config = get_config()
        from screend.ai.client import OllamaClient
        client = OllamaClient(config.ollama)
        ollama_ok = client.is_available()
        client.close()
        _json_response(self, {
            "status": "ok",
            "db_count": self.repo.get_all_count(),
            "ollama_ok": ollama_ok,
            "model": config.ollama.model,
        })

    def _handle_recent(self, limit: int) -> None:
        records = self.repo.get_recent(limit=limit)
        _json_response(self, [r.to_dict() for r in records])

    def _handle_search(self, query: str, limit: int) -> None:
        if not query:
            _error_response(self, 400, "q parameter required")
            return
        results = self.search_engine.search(query, limit=limit)
        _json_response(self, [
            {**r.screenshot.to_dict(), "score": r.score, "match_source": r.match_source}
            for r in results
        ])

    def _handle_get_screenshot(self, screenshot_id: int) -> None:
        record = self.repo.get_by_id(screenshot_id)
        if not record:
            _error_response(self, 404, "Screenshot not found")
            return
        _json_response(self, record.to_dict())

    def _handle_stats(self) -> None:
        _json_response(self, self.repo.get_stats())

    def _handle_ai_search(self, body: dict) -> None:
        query = body.get("query", "")
        if not query:
            _error_response(self, 400, "query is required")
            return

        config = get_config()
        from screend.ai.client import OllamaClient
        from screend.ai.prompts import build_search_prompt

        client = OllamaClient(config.ollama)
        try:
            response = client.chat(
                messages=[{"role": "user", "content": build_search_prompt(query)}],
                format_json=True,
            )
            data = response.as_json()
        except Exception as e:
            logger.error("AI search failed: %s", e)
            data = None
        finally:
            client.close()

        if data and "keywords" in data:
            expanded = " OR ".join(data["keywords"])
            results = self.search_engine.search(expanded, limit=20)
        else:
            results = self.search_engine.search(query, limit=20)

        _json_response(self, [
            {**r.screenshot.to_dict(), "score": r.score, "match_source": r.match_source}
            for r in results
        ])

    def _handle_reprocess(self, screenshot_id: int) -> None:
        record = self.repo.get_by_id(screenshot_id)
        if not record:
            _error_response(self, 404, "Screenshot not found")
            return

        path = Path(record.current_path)
        if not path.exists():
            _error_response(self, 404, "Screenshot file not found on disk")
            return

        config = get_config()
        from screend.ai.analyzer import ScreenshotAnalyzer
        analyzer = ScreenshotAnalyzer(config)
        try:
            analysis = analyzer.analyze(path)
            self.repo.update(
                screenshot_id,
                summary=analysis.summary,
                category=analysis.category,
                app=analysis.app,
                project=analysis.project,
                ocr_text=analysis.ocr_text,
                ocr_confidence=analysis.ocr_confidence,
                ai_raw_response=analysis.ai_raw_response,
            )
        finally:
            analyzer.close()

        updated = self.repo.get_by_id(screenshot_id)
        _json_response(self, updated.to_dict() if updated else {})


def create_server(
    host: str = "127.0.0.1",
    port: int = 7899,
    repo: ScreenshotRepository | None = None,
) -> HTTPServer:
    """Create the API server with shared database connections."""
    config = get_config()

    if repo is None:
        repo = ScreenshotRepository(config.db_path)

    conn = init_database(config.db_path)
    lock = threading.Lock()
    search = SearchEngine(conn, lock)

    # Inject shared state into handler class
    _APIHandler.repo = repo
    _APIHandler.search_engine = search

    server = HTTPServer((host, port), _APIHandler)
    logger.info("API server created on %s:%d", host, port)
    return server


def start_api_thread(
    host: str = "127.0.0.1",
    port: int = 7899,
    repo: ScreenshotRepository | None = None,
) -> threading.Thread:
    """Start the API server in a background daemon thread."""
    server = create_server(host, port, repo)
    thread = threading.Thread(
        target=server.serve_forever,
        name="api-server",
        daemon=True,
    )
    thread.start()
    logger.info("API server started on http://%s:%d", host, port)
    return thread
