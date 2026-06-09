"""Dashboard and notification UI."""

from amars_ai_assistant.ui.notifications import send_toast
from amars_ai_assistant.ui.system_tray import SystemTray

__all__ = [
    "send_toast",
    "SystemTray",
]
