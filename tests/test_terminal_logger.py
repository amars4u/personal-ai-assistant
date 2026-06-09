"""Tests for terminal command logger."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

import pytest

from amars_ai_assistant.observer.terminal_logger import TerminalCommand, TerminalLogger


class TestTerminalLogger:
    """Tests for the TerminalLogger class."""

    def test_init_defaults(self):
        logger = TerminalLogger()
        assert logger.poll_interval == 15.0
        assert not logger.is_running

    def test_command_dataclass(self):
        cmd = TerminalCommand(command="git status", shell="powershell", timestamp=1234.0)
        assert cmd.command == "git status"
        assert cmd.shell == "powershell"

    def test_read_new_lines(self):
        """Test reading new lines appended to a history file."""
        tl = TerminalLogger()

        with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False, encoding="utf-8") as f:
            f.write("old command 1\nold command 2\n")
            path = f.name

        try:
            # Initialize position to end
            tl._last_positions[path] = Path(path).stat().st_size

            # Append new lines
            with open(path, "a", encoding="utf-8") as f:
                f.write("new command 1\nnew command 2\n")

            commands = tl._read_new_lines(path, "test_shell")
            assert len(commands) == 2
            assert commands[0].command == "new command 1"
            assert commands[1].command == "new command 2"
            assert commands[0].shell == "test_shell"
        finally:
            os.unlink(path)

    def test_read_new_lines_no_change(self):
        """No commands returned if file hasn't changed."""
        tl = TerminalLogger()

        with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False, encoding="utf-8") as f:
            f.write("old command\n")
            path = f.name

        try:
            tl._last_positions[path] = Path(path).stat().st_size
            commands = tl._read_new_lines(path, "test_shell")
            assert len(commands) == 0
        finally:
            os.unlink(path)

    def test_skips_comments(self):
        """Lines starting with # are skipped."""
        tl = TerminalLogger()

        with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False, encoding="utf-8") as f:
            f.write("")
            path = f.name

        try:
            tl._last_positions[path] = 0
            with open(path, "a", encoding="utf-8") as f:
                f.write("# timestamp comment\nactual command\n")

            commands = tl._read_new_lines(path, "bash")
            assert len(commands) == 1
            assert commands[0].command == "actual command"
        finally:
            os.unlink(path)

    def test_start_stop_no_files(self):
        """Start is a no-op when no history files are discovered."""
        tl = TerminalLogger()
        tl._history_files = {}  # Force empty
        tl.start()
        assert not tl.is_running  # Should not start
