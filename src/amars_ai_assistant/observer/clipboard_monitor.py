"""Clipboard monitor — tracks text clipboard changes."""

from __future__ import annotations

import logging
import re
import threading
import time
from dataclasses import dataclass
from typing import Callable

logger = logging.getLogger(__name__)


@dataclass
class ClipboardEvent:
    """A clipboard content change."""
    content: str
    timestamp: float
    length: int


class ClipboardMonitor:
    """Monitors the system clipboard for text changes at regular intervals."""

    MAX_CONTENT_LENGTH = 500  # Only store first N chars

    def __init__(
        self,
        poll_interval: float = 3.0,
        redact_patterns: list[str] | None = None,
        on_clipboard_change: Callable[[ClipboardEvent], None] | None = None,
    ) -> None:
        self.poll_interval = poll_interval
        self.redact_patterns = [re.compile(p, re.IGNORECASE) for p in (redact_patterns or [])]
        self.on_clipboard_change = on_clipboard_change

        self._running = False
        self._thread: threading.Thread | None = None
        self._last_content: str = ""

    def _is_sensitive(self, text: str) -> bool:
        for pattern in self.redact_patterns:
            if pattern.search(text):
                return True
        return False

    def _poll(self) -> None:
        import pyperclip

        # Capture initial state so we don't fire on startup
        try:
            self._last_content = pyperclip.paste() or ""
        except Exception:
            self._last_content = ""

        while self._running:
            try:
                current = pyperclip.paste() or ""
                if current and current != self._last_content:
                    self._last_content = current

                    # Skip sensitive content
                    if self._is_sensitive(current):
                        logger.debug("Clipboard change skipped (sensitive content)")
                        continue

                    # Truncate for storage
                    stored = current[: self.MAX_CONTENT_LENGTH]
                    event = ClipboardEvent(
                        content=stored,
                        timestamp=time.time(),
                        length=len(current),
                    )
                    if self.on_clipboard_change:
                        self.on_clipboard_change(event)
            except Exception:
                logger.debug("Clipboard read error", exc_info=True)

            time.sleep(self.poll_interval)

    def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(target=self._poll, daemon=True, name="ClipboardMonitor")
        self._thread.start()
        logger.info("Clipboard monitor started (poll every %.1fs)", self.poll_interval)

    def stop(self) -> None:
        self._running = False
        if self._thread:
            self._thread.join(timeout=self.poll_interval + 1)
            self._thread = None
        logger.info("Clipboard monitor stopped")

    @property
    def is_running(self) -> bool:
        return self._running
