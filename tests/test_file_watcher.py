"""Tests for file watcher."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from amars_ai_assistant.observer.file_watcher import FileChange, FileWatcher, _ChangeHandler


class TestFileWatcher:
    """Tests for the FileWatcher class."""

    def test_init_with_directories(self, tmp_path):
        watcher = FileWatcher(
            directories=[str(tmp_path)],
            on_file_change=lambda c: None,
        )
        assert not watcher.is_running
        assert tmp_path in watcher.directories

    def test_init_no_directories(self):
        watcher = FileWatcher(directories=[], on_file_change=lambda c: None)
        assert watcher.directories == []

    def test_ignore_patterns(self):
        """Built-in ignore patterns should exclude common noise files."""
        handler = _ChangeHandler(callback=lambda c: None)
        assert ".db" in handler.IGNORE_PATTERNS
        assert ".pyc" in handler.IGNORE_PATTERNS

    def test_ignore_directories(self):
        """Should ignore .git, __pycache__, node_modules, etc."""
        handler = _ChangeHandler(callback=lambda c: None)
        assert ".git" in handler.IGNORE_DIRS
        assert "__pycache__" in handler.IGNORE_DIRS
        assert "node_modules" in handler.IGNORE_DIRS

    def test_should_ignore_by_pattern(self):
        handler = _ChangeHandler(callback=lambda c: None)
        assert handler._should_ignore("data/activities.db")
        assert handler._should_ignore("src/__pycache__/module.pyc")
        assert not handler._should_ignore("src/main.py")

    def test_start_stop_no_crash(self, tmp_path):
        """Start and stop should not raise with valid directories."""
        watcher = FileWatcher(
            directories=[str(tmp_path)],
            on_file_change=lambda c: None,
        )
        watcher.start()
        assert watcher.is_running
        watcher.stop()
        assert not watcher.is_running


class TestFileChange:
    def test_dataclass(self):
        change = FileChange(
            path="/src/main.py",
            event_type="modified",
            is_directory=False,
            dest_path=None,
        )
        assert change.path == "/src/main.py"
        assert change.event_type == "modified"
        assert not change.is_directory
