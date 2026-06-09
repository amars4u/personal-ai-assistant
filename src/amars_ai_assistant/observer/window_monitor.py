"""Window monitor - captures the active window title and process name."""

from __future__ import annotations

import logging
import re
import threading
import time
from dataclasses import dataclass
from typing import Callable

import psutil

logger = logging.getLogger(__name__)


@dataclass
class WindowInfo:
    """Information about the currently active window."""
    title: str
    process_name: str
    pid: int
    timestamp: float


def _get_active_window_win32() -> WindowInfo | None:
    """Get active window info using Win32 APIs."""
    try:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return None

        # Get window title
        length = user32.GetWindowTextLengthW(hwnd)
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        title = buf.value

        # Get process ID
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        pid_val = pid.value

        # Get process name
        try:
            proc = psutil.Process(pid_val)
            process_name = proc.name()
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            process_name = "unknown"

        return WindowInfo(
            title=title,
            process_name=process_name,
            pid=pid_val,
            timestamp=time.time(),
        )
    except Exception:
        logger.debug("Failed to get active window", exc_info=True)
        return None


class WindowMonitor:
    """Monitors the active window at regular intervals."""

    def __init__(
        self,
        poll_interval: float = 5.0,
        blocked_apps: list[str] | None = None,
        redact_patterns: list[str] | None = None,
        on_window_change: Callable[[WindowInfo], None] | None = None,
    ) -> None:
        self.poll_interval = poll_interval
        self.blocked_apps = [a.lower() for a in (blocked_apps or [])]
        self.redact_patterns = [re.compile(p, re.IGNORECASE) for p in (redact_patterns or [])]
        self.on_window_change = on_window_change

        self._running = False
        self._thread: threading.Thread | None = None
        self._last_window: WindowInfo | None = None

    def _is_blocked(self, info: WindowInfo) -> bool:
        """Check if the window's app is in the blocklist."""
        return info.process_name.lower() in self.blocked_apps

    def _redact_title(self, title: str) -> str:
        """Redact sensitive patterns from window titles."""
        for pattern in self.redact_patterns:
            if pattern.search(title):
                return "[REDACTED - sensitive content]"
        return title

    def _poll(self) -> None:
        """Poll loop running in a background thread."""
        while self._running:
            try:
                info = _get_active_window_win32()
                if info and not self._is_blocked(info):
                    info.title = self._redact_title(info.title)

                    # Only fire callback if window actually changed
                    if self._last_window is None or (
                        info.title != self._last_window.title
                        or info.process_name != self._last_window.process_name
                    ):
                        self._last_window = info
                        if self.on_window_change:
                            self.on_window_change(info)
            except Exception:
                logger.error("Error in window poll", exc_info=True)

            time.sleep(self.poll_interval)

    def start(self) -> None:
        """Start monitoring in a background thread."""
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(target=self._poll, daemon=True, name="WindowMonitor")
        self._thread.start()
        logger.info("Window monitor started (poll every %.1fs)", self.poll_interval)

    def stop(self) -> None:
        """Stop monitoring."""
        self._running = False
        if self._thread:
            self._thread.join(timeout=self.poll_interval + 1)
            self._thread = None
        logger.info("Window monitor stopped")

    @property
    def is_running(self) -> bool:
        return self._running
