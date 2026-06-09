"""Windows toast notifications."""

from __future__ import annotations

import base64
import logging
import subprocess

logger = logging.getLogger(__name__)


def send_toast(title: str, message: str, app_name: str = "Amar's AI Assistant") -> None:
    """Send a Windows toast notification.

    Uses PowerShell with base64-encoded script to prevent injection.
    Falls back silently on other platforms.
    """
    try:
        # Build the script with proper escaping via variables, not string interpolation
        ps_script = (
            f"$t = '{_escape_ps(title)}'\n"
            f"$m = '{_escape_ps(message)}'\n"
            f"$a = '{_escape_ps(app_name)}'\n"
            "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, "
            "ContentType = WindowsRuntime] > $null\n"
            "$template = [Windows.UI.Notifications.ToastNotificationManager]::"
            "GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02)\n"
            "$textNodes = $template.GetElementsByTagName('text')\n"
            "$textNodes.Item(0).AppendChild($template.CreateTextNode($t))\n"
            "$textNodes.Item(1).AppendChild($template.CreateTextNode($m))\n"
            "$toast = [Windows.UI.Notifications.ToastNotification]::new($template)\n"
            "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($a).Show($toast)"
        )
        # Encode as base64 UTF-16LE for -EncodedCommand (immune to injection)
        encoded = base64.b64encode(ps_script.encode("utf-16-le")).decode("ascii")
        proc = subprocess.Popen(
            ["powershell", "-WindowStyle", "Hidden", "-EncodedCommand", encoded],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        # Wait briefly to avoid process leaks
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
        logger.debug("Toast notification sent: %s", title)
    except Exception:
        logger.debug("Toast notification failed", exc_info=True)


def _escape_ps(text: str) -> str:
    """Escape single quotes for PowerShell string embedding."""
    return text.replace("'", "''").replace("\n", " ").replace("\r", "")
