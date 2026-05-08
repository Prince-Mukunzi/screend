"""Shared constants for screend."""

from __future__ import annotations

import re
from pathlib import Path

# ── Identity ───────────────────────────────────────────────────────────────────
APP_NAME = "screend"

# ── Paths (macOS-native) ──────────────────────────────────────────────────────
APP_SUPPORT_DIR = Path.home() / "Library" / "Application Support" / APP_NAME
DEFAULT_OUTPUT_DIR = Path.home() / "Documents" / "screenshots"
DEFAULT_DB_PATH = APP_SUPPORT_DIR / "screend.db"
DEFAULT_LOG_DIR = Path.home() / "Library" / "Logs" / APP_NAME
DEFAULT_CONFIG_DIR = APP_SUPPORT_DIR
DEFAULT_PID_FILE = APP_SUPPORT_DIR / "screend.pid"

# ── Screenshot Detection ──────────────────────────────────────────────────────
SCREENSHOT_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"^Screenshot \d{4}-\d{2}-\d{2} at \d{1,2}[\.\s]\d{2}[\.\s]\d{2}.*\.png$", re.I),
    re.compile(r"^Screen Shot \d{4}-\d{2}-\d{2} at \d{1,2}[\.\s]\d{2}[\.\s]\d{2}.*\.png$", re.I),
    re.compile(r"^Screen Recording \d{4}-\d{2}-\d{2}.*\.mov$", re.I),
    re.compile(r"^Simulator Screen Shot.*\.png$", re.I),
    re.compile(r"^CleanShot \d{4}-\d{2}-\d{2}.*\.png$", re.I),
]

# Supported image extensions for processing
SUPPORTED_EXTENSIONS = frozenset({".png", ".jpg", ".jpeg", ".tiff", ".bmp", ".gif", ".webp"})

# ── Filename Sanitization ─────────────────────────────────────────────────────
STOPWORDS = frozenset({
    "a", "an", "the", "is", "at", "in", "on", "of", "to", "for",
    "and", "or", "but", "with", "from", "by", "as", "this", "that",
    "it", "its", "are", "was", "were", "be", "been", "has", "have",
})

# Characters allowed in kebab-case filenames
KEBAB_CASE_RE = re.compile(r"[^a-z0-9\-]")
MULTI_DASH_RE = re.compile(r"-{2,}")

# ── Categories ────────────────────────────────────────────────────────────────
VALID_CATEGORIES = frozenset({
    "design",
    "code",
    "terminal",
    "ai",
    "meetings",
    "docs",
    "inspiration",
    "uncategorized",
    "archive",
})

DEFAULT_CATEGORY = "uncategorized"

# Category detection heuristics (for OCR-only fallback)
CATEGORY_HINTS: dict[str, list[str]] = {
    "terminal": ["$", ">>>", "bash", "zsh", "npm", "git ", "pip ", "brew "],
    "code": ["function", "class ", "import ", "def ", "const ", "return ", "=>"],
    "ai": ["ChatGPT", "Claude", "Gemini", "GPT-4", "Copilot", "Ollama"],
    "design": ["Figma", "Sketch", "Adobe", "Canva", "Framer"],
    "meetings": ["Zoom", "Google Meet", "Teams", "Slack huddle"],
    "docs": ["Notion", "Google Docs", "Confluence", "README"],
}

# ── API ───────────────────────────────────────────────────────────────────────
DEFAULT_API_PORT = 7899
DEFAULT_API_HOST = "127.0.0.1"

# ── Processing ────────────────────────────────────────────────────────────────
DEBOUNCE_SECONDS = 2.0
FILE_STABILITY_CHECK_INTERVAL = 0.5  # seconds between size checks
FILE_STABILITY_CHECKS = 3  # number of stable reads required
MAX_FILENAME_LENGTH = 60
MAX_RETRIES = 3
PROCESSED_TTL_SECONDS = 300  # evict from processed set after 5 minutes
