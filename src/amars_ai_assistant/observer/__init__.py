"""Activity observation layer - monitors what you're working on."""

from amars_ai_assistant.observer.clipboard_monitor import ClipboardMonitor
from amars_ai_assistant.observer.file_watcher import FileWatcher
from amars_ai_assistant.observer.git_monitor import GitMonitor
from amars_ai_assistant.observer.terminal_logger import TerminalLogger
from amars_ai_assistant.observer.window_monitor import WindowMonitor

__all__ = [
    "ClipboardMonitor",
    "FileWatcher",
    "GitMonitor",
    "TerminalLogger",
    "WindowMonitor",
]
