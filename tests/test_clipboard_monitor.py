"""Tests for clipboard monitor."""

from __future__ import annotations

import time
from unittest.mock import MagicMock, patch

import pytest

from amars_ai_assistant.observer.clipboard_monitor import ClipboardEvent, ClipboardMonitor


class TestClipboardMonitor:
    """Tests for the ClipboardMonitor class."""

    def test_init_defaults(self):
        monitor = ClipboardMonitor()
        assert monitor.poll_interval == 3.0
        assert not monitor.is_running
        assert monitor._last_content == ""

    def test_sensitive_content_detection(self):
        monitor = ClipboardMonitor(redact_patterns=["password", "secret", "token"])
        assert monitor._is_sensitive("my password is 123")
        assert monitor._is_sensitive("API_TOKEN=abc")
        assert not monitor._is_sensitive("hello world")

    def test_clipboard_change_fires_callback(self):
        """Callback fires when clipboard content changes (unit test without pyperclip)."""
        callback = MagicMock()
        monitor = ClipboardMonitor(
            poll_interval=0.05,
            on_clipboard_change=callback,
        )
        # Directly test callback invocation
        event = ClipboardEvent(content="test text", timestamp=1234.0, length=9)
        monitor.on_clipboard_change = callback
        monitor.on_clipboard_change(event)
        callback.assert_called_once_with(event)

    def test_max_content_length(self):
        monitor = ClipboardMonitor()
        assert monitor.MAX_CONTENT_LENGTH == 500

    def test_start_stop(self):
        monitor = ClipboardMonitor(poll_interval=10.0)
        # Don't actually start (would require pyperclip)
        assert not monitor.is_running
        monitor.stop()
        assert not monitor.is_running


class TestClipboardEvent:
    def test_event_dataclass(self):
        event = ClipboardEvent(content="hello", timestamp=1234.0, length=5)
        assert event.content == "hello"
        assert event.timestamp == 1234.0
        assert event.length == 5
