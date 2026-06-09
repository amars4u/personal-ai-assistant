"""Terminal command logger — captures recent shell history."""

from __future__ import annotations

import logging
import os
import re
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

logger = logging.getLogger(__name__)

# Patterns that indicate a command contains secrets
_SECRET_PATTERNS = [
    re.compile(r'--password[= ]', re.IGNORECASE),
    re.compile(r'--secret[= ]', re.IGNORECASE),
    re.compile(r'--token[= ]', re.IGNORECASE),
    re.compile(r'--api[_-]?key[= ]', re.IGNORECASE),
    re.compile(r'-p\s+\S+', re.IGNORECASE),  # mysql -p
    re.compile(r'\bAPI_KEY=', re.IGNORECASE),
    re.compile(r'\bSECRET=', re.IGNORECASE),
    re.compile(r'\bTOKEN=', re.IGNORECASE),
    re.compile(r'\bPASSWORD=', re.IGNORECASE),
    re.compile(r'\bcurl\b.*-[uH]\s', re.IGNORECASE),  # curl with auth headers
    re.compile(r'\bBearer\s+\S+', re.IGNORECASE),
]


def _redact_command(cmd: str) -> str | None:
    """Return None if command should be skipped, or redacted version."""
    for pattern in _SECRET_PATTERNS:
        if pattern.search(cmd):
            return None  # Skip entirely — don't log commands with secrets
    return cmd


@dataclass
class TerminalCommand:
    """A captured terminal command."""
    command: str
    shell: str  # powershell, cmd, bash
    timestamp: float


class TerminalLogger:
    """Monitors shell history files for new commands.

    Supports PowerShell (ConsoleHost_history.txt) and bash (~/.bash_history).
    """

    def __init__(
        self,
        poll_interval: float = 15.0,
        on_command: Callable[[TerminalCommand], None] | None = None,
    ) -> None:
        self.poll_interval = poll_interval
        self.on_command = on_command
        self._running = False
        self._thread: threading.Thread | None = None
        self._last_positions: dict[str, int] = {}
        self._history_files = self._discover_history_files()

    @staticmethod
    def _discover_history_files() -> dict[str, str]:
        """Find shell history files on the system."""
        files: dict[str, str] = {}

        # PowerShell history
        appdata = os.environ.get("APPDATA", "")
        if appdata:
            ps_history = Path(appdata) / "Microsoft" / "Windows" / "PowerShell" / "PSReadLine" / "ConsoleHost_history.txt"
            if ps_history.exists():
                files["powershell"] = str(ps_history)

        # Bash history (WSL or Git Bash)
        home = Path.home()
        bash_hist = home / ".bash_history"
        if bash_hist.exists():
            files["bash"] = str(bash_hist)

        logger.info("Discovered %d shell history files", len(files))
        return files

    def _read_new_lines(self, path: str, shell: str) -> list[TerminalCommand]:
        """Read new lines appended since last check."""
        commands: list[TerminalCommand] = []
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                f.seek(0, 2)  # End of file
                current_size = f.tell()

                last_pos = self._last_positions.get(path, current_size)
                if current_size <= last_pos:
                    # File hasn't grown (or was truncated)
                    self._last_positions[path] = current_size
                    return commands

                f.seek(last_pos)
                new_lines = f.readlines()
                self._last_positions[path] = f.tell()

                for line in new_lines:
                    cmd = line.strip()
                    if cmd and not cmd.startswith("#"):
                        safe_cmd = _redact_command(cmd)
                        if safe_cmd is not None:
                            commands.append(TerminalCommand(
                                command=safe_cmd,
                                shell=shell,
                                timestamp=time.time(),
                            ))
        except Exception:
            logger.debug("Failed to read history file: %s", path, exc_info=True)

        return commands

    def _poll(self) -> None:
        # Initialize positions to end of file (don't replay old history)
        for path in self._history_files.values():
            try:
                self._last_positions[path] = Path(path).stat().st_size
            except OSError:
                self._last_positions[path] = 0

        while self._running:
            for shell, path in self._history_files.items():
                new_commands = self._read_new_lines(path, shell)
                for cmd in new_commands:
                    if self.on_command:
                        try:
                            self.on_command(cmd)
                        except Exception:
                            logger.error("Error in terminal command callback", exc_info=True)

            time.sleep(self.poll_interval)

    def start(self) -> None:
        if self._running or not self._history_files:
            if not self._history_files:
                logger.info("No shell history files found, terminal logger disabled")
            return
        self._running = True
        self._thread = threading.Thread(target=self._poll, daemon=True, name="TerminalLogger")
        self._thread.start()
        logger.info("Terminal logger started for: %s", ", ".join(self._history_files.keys()))

    def stop(self) -> None:
        self._running = False
        if self._thread:
            self._thread.join(timeout=self.poll_interval + 2)
            self._thread = None
        logger.info("Terminal logger stopped")

    @property
    def is_running(self) -> bool:
        return self._running
