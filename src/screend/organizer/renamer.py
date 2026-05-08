"""Filename generation and sanitization for screenshots."""

from __future__ import annotations

from pathlib import Path

from screend.constants import KEBAB_CASE_RE, MAX_FILENAME_LENGTH, MULTI_DASH_RE, STOPWORDS
from screend.logging_config import get_logger

logger = get_logger("organizer.renamer")


def sanitize_filename(suggested: str, max_length: int = MAX_FILENAME_LENGTH) -> str:
    """Convert an AI-suggested name into a clean kebab-case filename.

    Rules:
    - Lowercase only
    - Kebab-case (hyphens between words)
    - Remove stopwords
    - Remove special characters
    - Truncate to max length
    - Strip leading/trailing hyphens
    """
    name = suggested.lower().strip()

    # Remove file extension if present
    for ext in (".png", ".jpg", ".jpeg", ".gif", ".webp", ".tiff", ".bmp"):
        if name.endswith(ext):
            name = name[: -len(ext)]

    # Replace underscores and spaces with hyphens
    name = name.replace("_", "-").replace(" ", "-")

    # Remove non-alphanumeric characters (keep hyphens)
    name = KEBAB_CASE_RE.sub("", name)

    # Remove stopwords
    words = name.split("-")
    words = [w for w in words if w and w not in STOPWORDS]

    # Rejoin
    name = "-".join(words)

    # Collapse multiple hyphens
    name = MULTI_DASH_RE.sub("-", name)

    # Strip leading/trailing hyphens
    name = name.strip("-")

    # Truncate to max length (break at word boundary)
    if len(name) > max_length:
        truncated = name[:max_length]
        last_dash = truncated.rfind("-")
        if last_dash > max_length // 2:
            name = truncated[:last_dash]
        else:
            name = truncated

    # Fallback for empty result
    if not name:
        name = "screenshot"

    return name


def generate_unique_filename(
    base_name: str,
    extension: str,
    target_dir: Path,
) -> str:
    """Generate a unique filename, appending -2, -3, etc. on collision.

    Args:
        base_name: The sanitized kebab-case name (no extension).
        extension: File extension including dot (e.g., ".png").
        target_dir: Directory where the file will be placed.

    Returns:
        Unique filename with extension (e.g., "figma-modal-dark-2.png").
    """
    candidate = f"{base_name}{extension}"
    if not (target_dir / candidate).exists():
        return candidate

    # Collision — append incrementing suffix
    counter = 2
    while True:
        candidate = f"{base_name}-{counter}{extension}"
        if not (target_dir / candidate).exists():
            logger.debug("Collision resolved: %s → %s", base_name, candidate)
            return candidate
        counter += 1
        if counter > 999:
            # Safety valve
            import time
            candidate = f"{base_name}-{int(time.time())}{extension}"
            return candidate
