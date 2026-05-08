"""File mover — organizes screenshots into category/date/project folders."""

from __future__ import annotations

import os
import re
import shutil
from datetime import datetime
from pathlib import Path

from screend.config import AppConfig
from screend.constants import DEFAULT_CATEGORY, VALID_CATEGORIES
from screend.logging_config import get_logger

logger = get_logger("organizer.mover")


def get_target_directory(
    config: AppConfig,
    category: str = DEFAULT_CATEGORY,
    project: str | None = None,
    created_at: datetime | None = None,
) -> Path:
    """Determine the target directory based on organization mode.

    Modes:
    - category: output_dir/{category}/
    - date: output_dir/{YYYY}/{MM}/
    - project: output_dir/{project}/
    - hybrid: output_dir/{category}/{YYYY-MM}/
    """
    base = config.output_dir
    created = created_at or datetime.now()

    # Validate category
    if category not in VALID_CATEGORIES:
        category = DEFAULT_CATEGORY

    mode = config.organization_mode

    if mode == "category":
        target = base / category
    elif mode == "date":
        target = base / str(created.year) / f"{created.month:02d}"
    elif mode == "project":
        proj = _sanitize_folder_name(project) if project else DEFAULT_CATEGORY
        target = base / proj
    elif mode == "hybrid":
        target = base / category / created.strftime("%Y-%m")
    else:
        logger.warning("Unknown organization mode '%s', using category", mode)
        target = base / category

    return target


def atomic_move(source: Path, destination: Path) -> Path:
    """Move a file atomically when possible.

    Uses os.rename() for same-filesystem moves (atomic on APFS).
    Falls back to copy-to-tmp + rename + unlink for cross-device moves.

    Args:
        source: Current file path.
        destination: Target file path.

    Returns:
        The destination path.

    Raises:
        FileNotFoundError: If source doesn't exist.
        OSError: If move fails.
    """
    if not source.exists():
        raise FileNotFoundError(f"Source file not found: {source}")

    try:
        # Atomic rename (same filesystem)
        os.rename(str(source), str(destination))
    except OSError:
        # Cross-device: copy to .tmp, atomic rename, delete source
        tmp = destination.with_suffix(destination.suffix + ".screend-tmp")
        try:
            shutil.copy2(str(source), str(tmp))
            os.rename(str(tmp), str(destination))
            source.unlink()
        except Exception:
            # Clean up tmp on failure
            tmp.unlink(missing_ok=True)
            raise

    return destination


def move_screenshot(
    source: Path,
    target_dir: Path,
    new_filename: str,
) -> Path:
    """Move a screenshot to the target directory with a new filename.

    Creates the target directory if it doesn't exist.
    Uses atomic_move for safety.

    Args:
        source: Current file path.
        target_dir: Destination directory.
        new_filename: New filename (with extension).

    Returns:
        The new file path.

    Raises:
        FileNotFoundError: If source doesn't exist.
        OSError: If move fails.
    """
    if not source.exists():
        raise FileNotFoundError(f"Source file not found: {source}")

    # Create target directory
    target_dir.mkdir(parents=True, exist_ok=True)

    destination = target_dir / new_filename

    # Safety: don't overwrite existing files
    if destination.exists() and destination != source:
        logger.warning("Destination already exists: %s", destination)
        stem = destination.stem
        ext = destination.suffix
        counter = 2
        while destination.exists():
            destination = target_dir / f"{stem}-{counter}{ext}"
            counter += 1

    logger.info("Moving: %s → %s", source.name, destination)
    return atomic_move(source, destination)


def ensure_category_folders(config: AppConfig) -> None:
    """Pre-create all category folders in the output directory."""
    for category in config.categories:
        folder = config.output_dir / category
        folder.mkdir(parents=True, exist_ok=True)
    logger.info("Category folders ready at %s", config.output_dir)


def _sanitize_folder_name(name: str) -> str:
    """Sanitize a string for use as a folder name."""
    name = name.strip().lower()
    name = re.sub(r"[^\w\s\-]", "", name)
    name = re.sub(r"[\s]+", "-", name)
    return name or "uncategorized"
