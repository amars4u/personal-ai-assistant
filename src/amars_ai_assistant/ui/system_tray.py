"""System tray app — background control via the Windows notification area."""

from __future__ import annotations

import logging
import threading
from typing import Callable

logger = logging.getLogger(__name__)


class SystemTray:
    """System tray icon with start/stop/status controls using pystray."""

    def __init__(
        self,
        name: str = "Amar's AI Assistant",
        on_start: Callable[[], None] | None = None,
        on_stop: Callable[[], None] | None = None,
        on_status: Callable[[], None] | None = None,
        on_analyze: Callable[[], None] | None = None,
        on_profile: Callable[[], None] | None = None,
        on_dashboard: Callable[[], None] | None = None,
        on_chat: Callable[[], None] | None = None,
        on_agents: Callable[[], None] | None = None,
        on_index: Callable[[], None] | None = None,
        on_quit: Callable[[], None] | None = None,
    ) -> None:
        self.name = name
        self._on_start = on_start
        self._on_stop = on_stop
        self._on_status = on_status
        self._on_analyze = on_analyze
        self._on_profile = on_profile
        self._on_dashboard = on_dashboard
        self._on_chat = on_chat
        self._on_agents = on_agents
        self._on_index = on_index
        self._on_quit = on_quit
        self._icon = None
        self._thread: threading.Thread | None = None

    def _create_icon_image(self):
        """Create a simple icon image using Pillow."""
        from PIL import Image, ImageDraw

        size = 64
        img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        # Blue circle with white "A"
        draw.ellipse([4, 4, size - 4, size - 4], fill=(30, 136, 229, 255))
        draw.text((size // 2 - 8, size // 2 - 12), "A", fill="white")
        return img

    def _build_menu(self):
        """Build the tray context menu."""
        import pystray

        def _start(icon, item):
            if self._on_start:
                self._on_start()

        def _stop(icon, item):
            if self._on_stop:
                self._on_stop()

        def _analyze(icon, item):
            if self._on_analyze:
                threading.Thread(target=self._on_analyze, daemon=True).start()

        def _profile(icon, item):
            if self._on_profile:
                threading.Thread(target=self._on_profile, daemon=True).start()

        def _status(icon, item):
            if self._on_status:
                threading.Thread(target=self._on_status, daemon=True).start()

        def _dashboard(icon, item):
            if self._on_dashboard:
                threading.Thread(target=self._on_dashboard, daemon=True).start()

        def _chat(icon, item):
            if self._on_chat:
                threading.Thread(target=self._on_chat, daemon=True).start()

        def _agents(icon, item):
            if self._on_agents:
                threading.Thread(target=self._on_agents, daemon=True).start()

        def _index(icon, item):
            if self._on_index:
                threading.Thread(target=self._on_index, daemon=True).start()

        def _quit(icon, item):
            if self._on_quit:
                self._on_quit()
            icon.stop()

        return pystray.Menu(
            pystray.MenuItem("Start Monitoring", _start),
            pystray.MenuItem("Stop Monitoring", _stop),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Show Status", _status),
            pystray.MenuItem("Work Profile", _profile),
            pystray.MenuItem("Run Analysis", _analyze),
            pystray.MenuItem("List Agents", _agents),
            pystray.MenuItem("Index Activities", _index),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("View Dashboard", _dashboard),
            pystray.MenuItem("Open Chat", _chat),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Quit", _quit),
        )

    def start(self) -> None:
        """Show the system tray icon (blocking — run in a thread)."""
        try:
            import pystray
        except ImportError:
            logger.warning("pystray not available, skipping system tray")
            return

        image = self._create_icon_image()
        menu = self._build_menu()
        self._icon = pystray.Icon(self.name, image, self.name, menu)

        self._thread = threading.Thread(target=self._icon.run, daemon=True, name="SystemTray")
        self._thread.start()
        logger.info("System tray icon started")

    def stop(self) -> None:
        """Remove the tray icon."""
        if self._icon:
            self._icon.stop()
            self._icon = None
        logger.info("System tray icon stopped")

    def notify(self, title: str, message: str) -> None:
        """Show a system notification via the tray icon."""
        if self._icon:
            try:
                self._icon.notify(message, title=title)
            except Exception:
                logger.debug("Failed to send tray notification", exc_info=True)

    @property
    def is_running(self) -> bool:
        return self._icon is not None
