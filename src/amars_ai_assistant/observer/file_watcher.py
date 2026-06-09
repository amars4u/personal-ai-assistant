"""File watcher - monitors file changes in configured directories."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Callable
from dataclasses import dataclass

from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers import Observer

logger = logging.getLogger(__name__)


@dataclass
class FileChange:
    """Represents a file system change event."""
    event_type: str  # created, modified, deleted, moved
    path: str
    is_directory: bool
    dest_path: str | None = None


class _ChangeHandler(FileSystemEventHandler):
    """Watchdog event handler that forwards events to a callback."""

    # File patterns to ignore
    IGNORE_PATTERNS = {
        ".pyc", ".pyo", ".git", "__pycache__", ".vs", ".idea",
        "node_modules", ".venv", "bin", "obj", ".db-journal", ".db-wal", ".db-shm",
        ".pytest_cache", "TestResults", ".suo", ".user", ".db",
    }

    # Directory names to skip entirely
    IGNORE_DIRS = {
        "data", "chromadb", ".venv", "node_modules", "__pycache__",
        ".git", ".vs", ".idea", "bin", "obj", "TestResults", ".pytest_cache",
        ".ruff_cache", "dist", "build",
    }

    # Debounce: ignore repeated events for the same file within this window
    DEBOUNCE_SECONDS = 5.0

    def __init__(self, callback: Callable[[FileChange], None]) -> None:
        self.callback = callback
        self._last_event: dict[str, float] = {}

    def _should_ignore(self, path: str) -> bool:
        parts = Path(path).parts
        # Skip if any directory component is in the ignore list
        if any(part in self.IGNORE_DIRS for part in parts):
            return True
        # Skip by file extension/suffix
        return any(
            part.startswith(".git") or part in self.IGNORE_PATTERNS or part.endswith(tuple(self.IGNORE_PATTERNS))
            for part in parts
        )

    def _is_debounced(self, path: str) -> bool:
        """Return True if we recently fired an event for this same path."""
        import time
        now = time.time()
        last = self._last_event.get(path, 0)
        if now - last < self.DEBOUNCE_SECONDS:
            return True
        self._last_event[path] = now
        # Prune old entries to prevent memory leak
        if len(self._last_event) > 1000:
            cutoff = now - self.DEBOUNCE_SECONDS * 2
            self._last_event = {k: v for k, v in self._last_event.items() if v > cutoff}
        return False

    def _handle(self, event: FileSystemEvent, event_type: str) -> None:
        if self._should_ignore(event.src_path):
            return
        if self._is_debounced(event.src_path):
            return
        change = FileChange(
            event_type=event_type,
            path=event.src_path,
            is_directory=event.is_directory,
            dest_path=getattr(event, "dest_path", None),
        )
        try:
            self.callback(change)
        except Exception:
            logger.error("Error in file change callback", exc_info=True)

    def on_created(self, event: FileSystemEvent) -> None:
        self._handle(event, "created")

    def on_modified(self, event: FileSystemEvent) -> None:
        self._handle(event, "modified")

    def on_deleted(self, event: FileSystemEvent) -> None:
        self._handle(event, "deleted")

    def on_moved(self, event: FileSystemEvent) -> None:
        self._handle(event, "moved")


class FileWatcher:
    """Watches directories for file changes."""

    def __init__(
        self,
        directories: list[str],
        on_file_change: Callable[[FileChange], None] | None = None,
    ) -> None:
        self.directories = [Path(d) for d in directories if Path(d).exists()]
        self.on_file_change = on_file_change
        self._observer: Observer | None = None

    def start(self) -> None:
        """Start watching all configured directories."""
        if self._observer is not None:
            return

        if not self.on_file_change:
            logger.warning("No file change callback set, skipping file watcher")
            return

        self._observer = Observer()
        handler = _ChangeHandler(self.on_file_change)

        for directory in self.directories:
            self._observer.schedule(handler, str(directory), recursive=True)
            logger.info("Watching directory: %s", directory)

        self._observer.start()
        logger.info("File watcher started for %d directories", len(self.directories))

    def stop(self) -> None:
        """Stop watching."""
        if self._observer:
            self._observer.stop()
            self._observer.join(timeout=5)
            self._observer = None
        logger.info("File watcher stopped")

    @property
    def is_running(self) -> bool:
        return self._observer is not None and self._observer.is_alive()
