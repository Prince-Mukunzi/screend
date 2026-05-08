"""Daemon utilities — PID file locking and single-instance guard."""

from __future__ import annotations

import fcntl
import os
import signal
from pathlib import Path

from screend.constants import DEFAULT_PID_FILE
from screend.logging_config import get_logger

logger = get_logger("daemon")

_lock_fd: int | None = None


def acquire_lock(pid_file: Path = DEFAULT_PID_FILE) -> bool:
    """Acquire an exclusive PID file lock.

    Uses fcntl.flock() for atomic locking. Returns True if lock acquired,
    False if another instance is already running.
    """
    global _lock_fd

    pid_file.parent.mkdir(parents=True, exist_ok=True)

    try:
        _lock_fd = os.open(str(pid_file), os.O_CREAT | os.O_RDWR)
        fcntl.flock(_lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        # Write our PID
        os.ftruncate(_lock_fd, 0)
        os.write(_lock_fd, f"{os.getpid()}\n".encode())
        logger.info("Acquired PID lock: %s (pid=%d)", pid_file, os.getpid())
        return True
    except (OSError, BlockingIOError):
        # Another instance holds the lock
        if _lock_fd is not None:
            os.close(_lock_fd)
            _lock_fd = None
        return False


def release_lock(pid_file: Path = DEFAULT_PID_FILE) -> None:
    """Release the PID file lock."""
    global _lock_fd

    if _lock_fd is not None:
        try:
            fcntl.flock(_lock_fd, fcntl.LOCK_UN)
            os.close(_lock_fd)
        except OSError:
            pass
        _lock_fd = None

    pid_file.unlink(missing_ok=True)
    logger.info("Released PID lock")


def read_pid(pid_file: Path = DEFAULT_PID_FILE) -> int | None:
    """Read the PID from the lock file. Returns None if not running."""
    if not pid_file.exists():
        return None
    try:
        pid = int(pid_file.read_text().strip())
        # Check if process is actually running
        os.kill(pid, 0)
        return pid
    except (ValueError, ProcessLookupError, PermissionError):
        return None


def is_running(pid_file: Path = DEFAULT_PID_FILE) -> bool:
    """Check if a screend instance is already running."""
    return read_pid(pid_file) is not None


def stop_running(pid_file: Path = DEFAULT_PID_FILE) -> bool:
    """Send SIGTERM to the running instance. Returns True if signal sent."""
    pid = read_pid(pid_file)
    if pid is None:
        return False
    try:
        os.kill(pid, signal.SIGTERM)
        logger.info("Sent SIGTERM to pid %d", pid)
        return True
    except (ProcessLookupError, PermissionError):
        return False
