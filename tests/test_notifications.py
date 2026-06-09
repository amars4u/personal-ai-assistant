"""Tests for notifications module."""

from __future__ import annotations

import base64
from unittest.mock import MagicMock, patch

from amars_ai_assistant.ui.notifications import _escape_ps, send_toast


class TestNotifications:
    """Tests for the notifications module."""

    def test_escape_ps_single_quotes(self):
        assert _escape_ps("it's a test") == "it''s a test"

    def test_escape_ps_newlines(self):
        assert _escape_ps("line1\nline2") == "line1 line2"

    def test_escape_ps_carriage_return(self):
        assert _escape_ps("line1\rline2") == "line1line2"

    def test_escape_ps_clean(self):
        assert _escape_ps("hello world") == "hello world"

    @patch("amars_ai_assistant.ui.notifications.subprocess")
    def test_send_toast_calls_powershell(self, mock_subprocess):
        mock_proc = MagicMock()
        mock_subprocess.Popen.return_value = mock_proc
        mock_subprocess.DEVNULL = -1
        mock_subprocess.CREATE_NO_WINDOW = 0x08000000
        mock_subprocess.TimeoutExpired = TimeoutError
        send_toast("Test Title", "Test Message")
        mock_subprocess.Popen.assert_called_once()
        call_args = mock_subprocess.Popen.call_args
        assert call_args[0][0][0] == "powershell"
        assert "-EncodedCommand" in call_args[0][0]

    @patch("amars_ai_assistant.ui.notifications.subprocess")
    def test_send_toast_custom_app_name(self, mock_subprocess):
        mock_proc = MagicMock()
        mock_subprocess.Popen.return_value = mock_proc
        mock_subprocess.DEVNULL = -1
        mock_subprocess.CREATE_NO_WINDOW = 0x08000000
        mock_subprocess.TimeoutExpired = TimeoutError
        send_toast("Title", "Msg", app_name="Custom App")
        call_args = mock_subprocess.Popen.call_args
        # Decode the base64-encoded PowerShell command and verify content
        encoded = call_args[0][0][-1]
        decoded = base64.b64decode(encoded).decode("utf-16-le")
        assert "Custom App" in decoded

    @patch("amars_ai_assistant.ui.notifications.subprocess")
    def test_send_toast_waits_for_process(self, mock_subprocess):
        mock_proc = MagicMock()
        mock_subprocess.Popen.return_value = mock_proc
        mock_subprocess.DEVNULL = -1
        mock_subprocess.CREATE_NO_WINDOW = 0x08000000
        mock_subprocess.TimeoutExpired = TimeoutError
        send_toast("Title", "Msg")
        mock_proc.wait.assert_called_once_with(timeout=5)
