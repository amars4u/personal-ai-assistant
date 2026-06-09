"""Git monitor - tracks git activity across repositories."""

from __future__ import annotations

import logging
import subprocess
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

logger = logging.getLogger(__name__)


@dataclass
class GitEvent:
    """Represents a git activity event."""
    event_type: str  # commit, branch_switch, push, pull
    repo_path: str
    branch: str
    details: str
    metadata: dict = field(default_factory=dict)


def _run_git(repo: Path, *args: str) -> str | None:
    """Run a git command and return stdout, or None on failure."""
    try:
        result = subprocess.run(
            ["git", *args],
            cwd=str(repo),
            capture_output=True,
            text=True,
            timeout=10,
        )
        if result.returncode == 0:
            return result.stdout.strip()
    except (subprocess.TimeoutExpired, FileNotFoundError):
        pass
    return None


class GitMonitor:
    """Monitors git repositories for activity changes."""

    def __init__(
        self,
        repo_directories: list[str],
        poll_interval: float = 30.0,
        on_git_event: Callable[[GitEvent], None] | None = None,
    ) -> None:
        self.repos = self._discover_repos(repo_directories)
        self.poll_interval = poll_interval
        self.on_git_event = on_git_event

        self._running = False
        self._thread: threading.Thread | None = None
        # Track last known state per repo
        self._last_branch: dict[str, str] = {}
        self._last_commit: dict[str, str] = {}

    @staticmethod
    def _discover_repos(directories: list[str]) -> list[Path]:
        """Find git repositories in the given directories."""
        repos = []
        for d in directories:
            path = Path(d)
            if not path.exists():
                continue
            # Check if directory itself is a repo
            if (path / ".git").exists():
                repos.append(path)
            # Check immediate subdirectories
            for child in path.iterdir():
                if child.is_dir() and (child / ".git").exists():
                    repos.append(child)
        logger.info("Discovered %d git repositories", len(repos))
        return repos

    def _check_repo(self, repo: Path) -> None:
        """Check a single repo for changes."""
        repo_key = str(repo)

        # Current branch
        branch = _run_git(repo, "rev-parse", "--abbrev-ref", "HEAD")
        if not branch:
            return

        # Check for branch switch
        prev_branch = self._last_branch.get(repo_key)
        if prev_branch and branch != prev_branch:
            self._emit(GitEvent(
                event_type="branch_switch",
                repo_path=repo_key,
                branch=branch,
                details=f"Switched from {prev_branch} to {branch}",
            ))
        self._last_branch[repo_key] = branch

        # Latest commit hash
        commit = _run_git(repo, "rev-parse", "HEAD")
        if not commit:
            return

        prev_commit = self._last_commit.get(repo_key)
        if prev_commit and commit != prev_commit:
            # New commit(s) detected — get the latest message
            log = _run_git(repo, "log", f"{prev_commit}..{commit}", "--oneline", "--no-decorate")
            if log:
                commit_count = len(log.splitlines())
                last_msg = _run_git(repo, "log", "-1", "--format=%s")
                files_changed = _run_git(repo, "diff", "--stat", f"{prev_commit}..{commit}", "--", ".")
                self._emit(GitEvent(
                    event_type="commit",
                    repo_path=repo_key,
                    branch=branch,
                    details=f"{commit_count} new commit(s). Latest: {last_msg}",
                    metadata={
                        "commit_count": commit_count,
                        "latest_message": last_msg or "",
                        "files_changed_summary": files_changed or "",
                    },
                ))
        self._last_commit[repo_key] = commit

    def _emit(self, event: GitEvent) -> None:
        if self.on_git_event:
            try:
                self.on_git_event(event)
            except Exception:
                logger.error("Error in git event callback", exc_info=True)

    def _poll(self) -> None:
        """Poll loop running in background thread."""
        # Initial snapshot — don't fire events on first run
        for repo in self.repos:
            branch = _run_git(repo, "rev-parse", "--abbrev-ref", "HEAD")
            commit = _run_git(repo, "rev-parse", "HEAD")
            if branch:
                self._last_branch[str(repo)] = branch
            if commit:
                self._last_commit[str(repo)] = commit

        while self._running:
            time.sleep(self.poll_interval)
            for repo in self.repos:
                try:
                    self._check_repo(repo)
                except Exception:
                    logger.error("Error checking repo %s", repo, exc_info=True)

    def start(self) -> None:
        """Start monitoring in a background thread."""
        if self._running or not self.repos:
            return
        self._running = True
        self._thread = threading.Thread(target=self._poll, daemon=True, name="GitMonitor")
        self._thread.start()
        logger.info("Git monitor started for %d repos (poll every %.0fs)", len(self.repos), self.poll_interval)

    def stop(self) -> None:
        """Stop monitoring."""
        self._running = False
        if self._thread:
            self._thread.join(timeout=self.poll_interval + 2)
            self._thread = None
        logger.info("Git monitor stopped")

    @property
    def is_running(self) -> bool:
        return self._running
