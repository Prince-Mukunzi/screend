"""Configuration loader for screend.

Loads config from (in priority order):
1. Environment variables (SCREEND_* prefix)
2. ~/.config/screend/config.yaml or ~/Library/Application Support/screend/config.yaml
3. Bundled config.default.yaml
4. Hardcoded defaults
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from screend.constants import (
    APP_SUPPORT_DIR,
    DEFAULT_API_PORT,
    DEFAULT_CATEGORY,
    DEFAULT_DB_PATH,
    DEFAULT_LOG_DIR,
    DEFAULT_OUTPUT_DIR,
    VALID_CATEGORIES,
)


@dataclass
class OllamaConfig:
    """Ollama API configuration."""

    base_url: str = "http://localhost:11434"
    model: str = "gemma4:e2b"
    timeout: int = 30
    max_retries: int = 3
    temperature: float = 0.1


@dataclass
class AIConfig:
    """AI feature configuration."""

    enabled: bool = True
    auto_detect: bool = True
    fallback: str = "ocr"  # "ocr" | "skip"
    ollama: OllamaConfig = field(default_factory=OllamaConfig)


@dataclass
class AppConfig:
    """Application configuration — single source of truth."""

    # Watch settings
    watch_folders: list[Path] = field(default_factory=lambda: [
        Path.home() / "Desktop",
        Path.home() / "Downloads",
    ])
    screenshot_patterns: list[str] = field(default_factory=lambda: [
        "Screenshot *.png",
        "Screen Shot *.png",
        "Screen Recording *.mov",
        "Simulator Screen Shot*.png",
        "CleanShot *.png",
    ])
    ignore_patterns: list[str] = field(default_factory=lambda: [
        "*.DS_Store",
        ".localized",
    ])

    # Output
    output_dir: Path = field(default_factory=lambda: DEFAULT_OUTPUT_DIR)
    organization_mode: str = "category"  # category | date | project | hybrid
    categories: list[str] = field(default_factory=lambda: list(VALID_CATEGORIES - {"archive"}))

    # AI (nested)
    ai: AIConfig = field(default_factory=AIConfig)

    # Processing
    debounce_seconds: float = 2.0
    max_concurrent_processing: int = 2
    max_filename_length: int = 60
    retry_failed_after_seconds: int = 300

    # API server
    api_port: int = DEFAULT_API_PORT
    serve_api: bool = True

    # Notifications
    notifications: bool = False

    # Logging
    log_level: str = "INFO"
    log_dir: Path = field(default_factory=lambda: DEFAULT_LOG_DIR)

    # Database
    db_path: Path = field(default_factory=lambda: DEFAULT_DB_PATH)

    # Retention
    archive_after_days: int = 0
    delete_after_days: int = 0

    # Convenience accessors for backwards-compat
    @property
    def ollama(self) -> OllamaConfig:
        return self.ai.ollama

    def validate(self) -> list[str]:
        """Validate configuration. Returns list of error messages."""
        errors = []
        if self.organization_mode not in ("category", "date", "project", "hybrid"):
            errors.append(f"Invalid organization_mode: {self.organization_mode}")
        if self.debounce_seconds < 0.5:
            errors.append("debounce_seconds must be >= 0.5")
        if self.max_concurrent_processing < 1:
            errors.append("max_concurrent_processing must be >= 1")
        if self.api_port < 1 or self.api_port > 65535:
            errors.append(f"Invalid api_port: {self.api_port}")
        return errors


def _expand_path(p: str | Path) -> Path:
    """Expand ~ and env vars in a path."""
    return Path(os.path.expandvars(os.path.expanduser(str(p))))


def _merge_dicts(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    """Deep merge override into base."""
    result = base.copy()
    for key, value in override.items():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = _merge_dicts(result[key], value)
        else:
            result[key] = value
    return result


def _apply_env_vars(data: dict[str, Any]) -> dict[str, Any]:
    """Apply SCREEND_* environment variables as overrides.

    Convention: SCREEND_AI__OLLAMA__MODEL → ai.ollama.model
    """
    prefix = "SCREEND_"
    for key, value in os.environ.items():
        if not key.startswith(prefix):
            continue
        parts = key[len(prefix):].lower().split("__")
        target = data
        for part in parts[:-1]:
            target = target.setdefault(part, {})
        target[parts[-1]] = value
    return data


def _dict_to_config(data: dict[str, Any]) -> AppConfig:
    """Convert a raw config dict into a typed AppConfig."""
    # Handle nested AI > Ollama config
    ai_data = data.pop("ai", {})
    ollama_data = ai_data.pop("ollama", data.pop("ollama", {}))
    ollama = OllamaConfig(**{
        k: v for k, v in ollama_data.items()
        if k in OllamaConfig.__dataclass_fields__
    })
    ai_config = AIConfig(
        ollama=ollama,
        **{k: v for k, v in ai_data.items() if k in AIConfig.__dataclass_fields__ and k != "ollama"},
    )

    # Expand paths
    for path_key in ("output_dir", "log_dir", "db_path"):
        if path_key in data:
            data[path_key] = _expand_path(data[path_key])
    if "watch_folders" in data:
        data["watch_folders"] = [_expand_path(p) for p in data["watch_folders"]]

    # Filter to known fields only
    known_fields = set(AppConfig.__dataclass_fields__.keys())
    filtered = {k: v for k, v in data.items() if k in known_fields}

    return AppConfig(ai=ai_config, **filtered)


def _find_config_files() -> list[Path]:
    """Find config files in standard locations (ordered by priority)."""
    candidates = [
        APP_SUPPORT_DIR / "config.yaml",
        Path.home() / ".config" / "screend" / "config.yaml",
    ]
    return [p for p in candidates if p.exists()]


def _find_bundled_defaults() -> Path | None:
    """Find the bundled config.default.yaml."""
    # Check next to the package
    pkg_dir = Path(__file__).resolve().parent
    for candidate in [
        pkg_dir.parent.parent / "config.default.yaml",  # dev layout: src/screend/../../
        pkg_dir / "config.default.yaml",  # installed layout
    ]:
        if candidate.exists():
            return candidate
    return None


def load_config() -> AppConfig:
    """Load configuration from YAML files and environment variables.

    Priority: env vars > user config.yaml > bundled defaults > hardcoded
    """
    data: dict[str, Any] = {}

    # 1. Load bundled defaults
    defaults_path = _find_bundled_defaults()
    if defaults_path:
        with open(defaults_path) as f:
            data = yaml.safe_load(f) or {}

    # 2. Overlay user config (first found wins)
    user_configs = _find_config_files()
    if user_configs:
        with open(user_configs[0]) as f:
            user_data = yaml.safe_load(f) or {}
            data = _merge_dicts(data, user_data)

    # 3. Apply environment variables
    data = _apply_env_vars(data)

    # 4. Build typed config
    config = _dict_to_config(data)

    # 5. Validate
    errors = config.validate()
    if errors:
        import logging
        logger = logging.getLogger("screend.config")
        for err in errors:
            logger.warning("Config warning: %s", err)

    return config


# ── Singleton ─────────────────────────────────────────────────────────────────
_config: AppConfig | None = None


def get_config() -> AppConfig:
    """Get or create the singleton config instance."""
    global _config
    if _config is None:
        _config = load_config()
    return _config


def reset_config() -> None:
    """Reset the singleton — useful for testing."""
    global _config
    _config = None
