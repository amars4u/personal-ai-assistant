"""Tests for git monitor."""

from __future__ import annotations

import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from amars_ai_assistant.observer.git_monitor import GitEvent, GitMonitor


class TestGitMonitor:
    """Tests for the GitMonitor class."""

    def test_init_defaults(self):
        monitor = GitMonitor(
            repo_directories=[],
            on_git_event=lambda e: None,
        )
        assert not monitor.is_running
        assert monitor.poll_interval == 30

    def test_init_custom_interval(self):
        monitor = GitMonitor(
            repo_directories=[],
            on_git_event=lambda e: None,
            poll_interval=60,
        )
        assert monitor.poll_interval == 60

    def test_discover_repos(self, tmp_path):
        """Should discover .git directories in watched paths."""
        # Create a fake git repo
        git_dir = tmp_path / "myrepo" / ".git"
        git_dir.mkdir(parents=True)

        repos = GitMonitor._discover_repos([str(tmp_path)])
        repo_strs = [str(r) for r in repos]
        assert str(tmp_path / "myrepo") in repo_strs

    def test_start_stop(self):
        monitor = GitMonitor(
            repo_directories=[],
            on_git_event=lambda e: None,
        )
        # Empty repo list means nothing to poll, but start/stop should not crash
        monitor.start()
        # With no repos, implementation may skip starting the thread
        monitor.stop()
        assert not monitor.is_running


class TestGitEvent:
    def test_dataclass(self):
        event = GitEvent(
            event_type="commit",
            repo_path="/repos/test",
            branch="main",
            details="Added feature X",
            metadata={"hash": "abc123"},
        )
        assert event.event_type == "commit"
        assert event.branch == "main"
        assert event.metadata["hash"] == "abc123"
