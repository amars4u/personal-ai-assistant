"""Tests for system tray."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from amars_ai_assistant.ui.system_tray import SystemTray


class TestSystemTray:
    """Tests for the SystemTray class."""

    def test_init_defaults(self):
        tray = SystemTray()
        assert tray.name == "Amar's AI Assistant"
        assert not tray.is_running

    def test_init_custom_name(self):
        tray = SystemTray(name="Custom Tray")
        assert tray.name == "Custom Tray"

    def test_callbacks_stored(self):
        on_start = MagicMock()
        on_stop = MagicMock()
        on_status = MagicMock()
        tray = SystemTray(on_start=on_start, on_stop=on_stop, on_status=on_status)
        assert tray._on_start is on_start
        assert tray._on_stop is on_stop
        assert tray._on_status is on_status

    def test_create_icon_image(self):
        """Icon image should be a 64x64 RGBA image."""
        tray = SystemTray()
        img = tray._create_icon_image()
        assert img.size == (64, 64)
        assert img.mode == "RGBA"

    def test_notify_when_no_icon(self):
        """notify() should not crash when no icon is set."""
        tray = SystemTray()
        tray.notify("Test", "Message")  # Should not raise

    def test_stop_when_not_started(self):
        """stop() should not crash when tray was never started."""
        tray = SystemTray()
        tray.stop()  # Should not raise
        assert not tray.is_running
