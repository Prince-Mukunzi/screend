"""File system monitor for detecting new screenshots.

Uses watchdog to observe configured directories. Includes debouncing to ensure
files are fully written before enqueuing for processing.
"""

from __future__ import annotations

import fnmatch
import queue
import threading
import time
from pathlib import Path

from watchdog.events import FileCreatedEvent, FileMovedEvent, FileSystemEventHandler
from watchdog.observers import Observer

from screend.config import AppConfig
from screend.constants import PROCESSED_TTL_SECONDS, SUPPORTED_EXTENSIONS
from screend.logging_config import get_logger

logger = get_logger("watcher")


class _DebounceTimer:
    """Manages per-file debounce timers to avoid processing partially written files."""

    def __init__(self, delay: float) -> None:
        self._delay = delay
        self._timers: dict[str, threading.Timer] = {}
        self._lock = threading.Lock()

    def debounce(self, key: str, callback: callable, *args: object) -> None:
        """Schedule callback after delay. Resets if called again with same key."""
        with self._lock:
            existing = self._timers.get(key)
            if existing is not None:
                existing.cancel()

            timer = threading.Timer(self._delay, self._fire, args=(key, callback, args))
            timer.daemon = True
            self._timers[key] = timer
            timer.start()

    def _fire(self, key: str, callback: callable, args: tuple[object, ...]) -> None:
        with self._lock:
            self._timers.pop(key, None)
        callback(*args)

    def cancel_all(self) -> None:
        """Cancel all pending timers."""
        with self._lock:
            for timer in self._timers.values():
                timer.cancel()
            self._timers.clear()


def _is_file_stable(path: Path, checks: int = 3, interval: float = 0.5) -> bool:
    """Check if a file's size has stabilized (fully written).

    Reads the file size multiple times with a delay. If all reads match,
    the file is considered stable.
    """
    sizes: list[int] = []
    for _ in range(checks):
        if not path.exists():
            return False
        try:
            sizes.append(path.stat().st_size)
        except OSError:
            return False
        if len(sizes) >= 2 and sizes[-1] != sizes[-2]:
            # Size changed — file still being written
            return False
        time.sleep(interval)

    # All sizes must be equal and non-zero
    return len(sizes) == checks and sizes[0] > 0 and len(set(sizes)) == 1


class ScreenshotHandler(FileSystemEventHandler):
    """Watchdog event handler that detects new screenshots and enqueues them.

    Only processes files that:
    1. Match configured screenshot name patterns
    2. Have a supported image extension
    3. Are fully written (file size stable)
    """

    def __init__(
        self,
        processing_queue: queue.Queue[Path],
        config: AppConfig,
    ) -> None:
        super().__init__()
        self._queue = processing_queue
        self._config = config
        self._debouncer = _DebounceTimer(config.debounce_seconds)
        # Bounded processed set with TTL eviction
        self._processed: dict[str, float] = {}  # path -> timestamp
        self._processed_lock = threading.Lock()

    def on_created(self, event: FileCreatedEvent) -> None:
        """Handle file creation events."""
        if event.is_directory:
            return
        self._handle_file(Path(event.src_path))

    def on_moved(self, event: FileMovedEvent) -> None:
        """Handle file move events (some apps write then rename)."""
        if event.is_directory:
            return
        self._handle_file(Path(event.dest_path))

    def _handle_file(self, path: Path) -> None:
        """Check if file is a screenshot and schedule for processing."""
        # Quick extension check
        if path.suffix.lower() not in SUPPORTED_EXTENSIONS:
            return

        # Check against screenshot name patterns
        if not self._matches_pattern(path.name):
            logger.debug("Skipped (no pattern match): %s", path.name)
            return

        # Check ignore patterns
        for pattern in self._config.ignore_patterns:
            if fnmatch.fnmatch(path.name, pattern):
                logger.debug("Skipped (ignore pattern): %s", path.name)
                return

        logger.info("📸 Detected screenshot: [bold]%s[/bold]", path.name)
        self._debouncer.debounce(str(path), self._enqueue, path)

    def _matches_pattern(self, filename: str) -> bool:
        """Check if filename matches any configured screenshot pattern."""
        # Check glob patterns from config
        for pattern in self._config.screenshot_patterns:
            if fnmatch.fnmatch(filename, pattern):
                return True

        # Check regex patterns from constants (more precise)
        from screend.constants import SCREENSHOT_PATTERNS
        for regex in SCREENSHOT_PATTERNS:
            if regex.match(filename):
                return True

        return False

    def _enqueue(self, path: Path) -> None:
        """Verify file stability and add to processing queue."""
        path_key = str(path)

        # Evict stale entries and check for duplicates
        with self._processed_lock:
            now = time.monotonic()
            # Evict entries older than TTL
            stale = [k for k, ts in self._processed.items() if now - ts > PROCESSED_TTL_SECONDS]
            for k in stale:
                del self._processed[k]

            # Check if recently processed
            if path_key in self._processed:
                logger.debug("Already processed recently: %s", path.name)
                return

        if not path.exists():
            logger.warning("File disappeared before processing: %s", path.name)
            return

        if not _is_file_stable(path):
            logger.warning("File not stable (still being written?): %s", path.name)
            return

        # Mark as processed
        with self._processed_lock:
            self._processed[path_key] = time.monotonic()

        self._queue.put(path)
        logger.info("✅ Enqueued for processing: [bold]%s[/bold] (%s bytes)", path.name, path.stat().st_size)

    def cleanup(self) -> None:
        """Cancel pending timers."""
        self._debouncer.cancel_all()


class ScreenshotMonitor:
    """Watches configured directories for new screenshots.

    Includes health-check thread that detects observer death (e.g., after
    sleep/wake) and automatically restarts it.

    Usage:
        monitor = ScreenshotMonitor(config, processing_queue)
        monitor.start()
        # ... later ...
        monitor.stop()
    """

    def __init__(self, config: AppConfig, processing_queue: queue.Queue[Path]) -> None:
        self._config = config
        self._queue = processing_queue
        self._observer = Observer()
        self._handler = ScreenshotHandler(processing_queue, config)
        self._running = False
        self._health_thread: threading.Thread | None = None

    def start(self) -> None:
        """Start watching all configured directories."""
        self._running = True
        self._schedule_watches()
        self._observer.start()
        logger.info("🚀 Screenshot monitor started")

        # Start health-check thread for sleep/wake resilience
        self._health_thread = threading.Thread(
            target=self._health_check_loop,
            name="monitor-health",
            daemon=True,
        )
        self._health_thread.start()

    def _schedule_watches(self) -> None:
        """Schedule filesystem watches on configured directories."""
        for folder in self._config.watch_folders:
            folder = Path(folder).expanduser().resolve()
            if not folder.exists():
                logger.warning("Watch folder does not exist, skipping: %s", folder)
                continue
            if not folder.is_dir():
                logger.warning("Watch path is not a directory, skipping: %s", folder)
                continue

            self._observer.schedule(self._handler, str(folder), recursive=False)
            logger.info("👁️  Watching: [bold]%s[/bold]", folder)

    def _health_check_loop(self) -> None:
        """Periodic liveness check — catches observer death after sleep/wake."""
        while self._running:
            time.sleep(30)
            if self._running and not self._observer.is_alive():
                logger.warning("Observer died (sleep/wake?), restarting...")
                try:
                    self._observer = Observer()
                    self._schedule_watches()
                    self._observer.start()
                    logger.info("Observer restarted successfully")
                except Exception as e:
                    logger.error("Failed to restart observer: %s", e)

    def stop(self) -> None:
        """Stop watching and clean up."""
        logger.info("Stopping screenshot monitor...")
        self._running = False
        self._handler.cleanup()
        self._observer.stop()
        self._observer.join(timeout=5)
        logger.info("Screenshot monitor stopped")

    @property
    def is_alive(self) -> bool:
        """Check if the observer thread is running."""
        return self._observer.is_alive()
