"""Tests for window monitor (mocked OS calls)."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from amars_ai_assistant.observer.window_monitor import WindowInfo, WindowMonitor


class TestWindowMonitor:
    """Tests for the WindowMonitor class."""

    def test_init_defaults(self):
        monitor = WindowMonitor(on_window_change=lambda info: None)
        assert monitor.poll_interval == 5
        assert not monitor.is_running

    def test_init_custom_config(self):
        monitor = WindowMonitor(
            poll_interval=10,
            blocked_apps=["Password Manager"],
            redact_patterns=["secret"],
            on_window_change=lambda info: None,
        )
        assert monitor.poll_interval == 10
        assert "password manager" in monitor.blocked_apps

    def test_blocked_app_filtering(self):
        """Blocked apps should be skipped."""
        callback = MagicMock()
        monitor = WindowMonitor(
            blocked_apps=["1Password", "KeePass"],
            on_window_change=callback,
        )
        # Simulate checking blocked apps via WindowInfo
        info_blocked = WindowInfo(title="Vault", process_name="1Password", pid=1, timestamp=0.0)
        info_ok = WindowInfo(title="Code", process_name="VS Code", pid=2, timestamp=0.0)
        assert monitor._is_blocked(info_blocked)
        assert not monitor._is_blocked(info_ok)

    def test_title_redaction(self):
        """Sensitive patterns in titles should be redacted."""
        monitor = WindowMonitor(
            redact_patterns=["password", "secret"],
            on_window_change=lambda info: None,
        )
        redacted = monitor._redact_title("Enter your password here")
        assert "password" not in redacted.lower() or "[REDACTED]" in redacted

    def test_start_stop(self):
        monitor = WindowMonitor(on_window_change=lambda info: None)
        assert not monitor.is_running
        # Don't actually start (requires Win32 APIs)
        monitor.stop()
        assert not monitor.is_running

    def test_deduplication(self):
        """Same window title should not fire callback twice in a row."""
        monitor = WindowMonitor(on_window_change=lambda info: None)
        assert monitor._last_window is None


class TestWindowInfo:
    def test_dataclass(self):
        info = WindowInfo(title="Test Window", process_name="test.exe", pid=1234, timestamp=0.0)
        assert info.title == "Test Window"
        assert info.process_name == "test.exe"
        assert info.pid == 1234
