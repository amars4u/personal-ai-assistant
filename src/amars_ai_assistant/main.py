"""Amars AI Assistant - Main entry point.

Starts the observation layer and runs the assistant as a background service.
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import signal
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

from rich.console import Console
from rich.logging import RichHandler
from rich.panel import Panel
from rich.table import Table

from amars_ai_assistant.config import get_settings, load_settings
from amars_ai_assistant.learning.classifier import classify_from_window
from amars_ai_assistant.learning.pattern_miner import run_pattern_detection
from amars_ai_assistant.observer.clipboard_monitor import ClipboardEvent, ClipboardMonitor
from amars_ai_assistant.observer.file_watcher import FileChange, FileWatcher
from amars_ai_assistant.observer.git_monitor import GitEvent, GitMonitor
from amars_ai_assistant.observer.terminal_logger import TerminalCommand, TerminalLogger
from amars_ai_assistant.observer.window_monitor import WindowInfo, WindowMonitor
from amars_ai_assistant.recommender.analyzer import (
    analyze_with_llm,
    build_analysis_input,
    generate_weekly_report,
    parse_recommendations,
)
from amars_ai_assistant.storage import ActivityDatabase

console = Console()
logger = logging.getLogger("amars_ai_assistant")


class Assistant:
    """Main orchestrator that coordinates all components."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self._setup_logging()

        # Resolve paths relative to project root
        project_root = Path(__file__).parent.parent.parent
        db_path = project_root / self.settings.storage.database_path
        self.db = ActivityDatabase(db_path)

        self.session_id: int | None = None
        self._running = False

        # Observers
        self.window_monitor = WindowMonitor(
            poll_interval=self.settings.observer.poll_interval_seconds,
            blocked_apps=self.settings.observer.blocked_apps,
            redact_patterns=self.settings.observer.redact_patterns,
            on_window_change=self._on_window_change,
        )
        self.file_watcher = FileWatcher(
            directories=self.settings.observer.file_watch_directories,
            on_file_change=self._on_file_change,
        )
        self.git_monitor = GitMonitor(
            repo_directories=self.settings.observer.git_watch_directories,
            on_git_event=self._on_git_event,
        )

        # Clipboard monitor
        self.clipboard_monitor = ClipboardMonitor(
            poll_interval=self.settings.observer.poll_interval_seconds,
            redact_patterns=self.settings.observer.redact_patterns,
            on_clipboard_change=self._on_clipboard_change,
        )

        # Terminal command logger
        self.terminal_logger = TerminalLogger(
            on_command=self._on_terminal_command,
        )

        # Scheduler (lazy-initialised on start)
        self._scheduler = None

        # System tray (lazy-initialised on start)
        self._tray = None

        # Vector store (lazy-initialised on first use)
        self._vector_store = None

    def _setup_logging(self) -> None:
        logging.basicConfig(
            level=getattr(logging, self.settings.log_level, logging.INFO),
            format="%(message)s",
            handlers=[RichHandler(console=console, rich_tracebacks=True)],
        )

    def _index_activity(self, activity: dict) -> None:
        """Index a single activity into the vector store (best-effort)."""
        try:
            vs = self._get_vector_store()
            vs.add_activities([activity])
        except Exception:
            logger.debug("Vector indexing skipped", exc_info=True)

    def _on_window_change(self, info: WindowInfo) -> None:
        """Called when the active window changes."""
        category = classify_from_window(info.title, info.process_name)
        activity = {
            "type": category,
            "source": info.process_name,
            "title": info.title,
            "timestamp": datetime.now().isoformat(),
        }
        self.db.record_activity(
            activity_type=category,
            source=info.process_name,
            title=info.title,
            metadata={"pid": info.pid},
            session_id=self.session_id,
        )
        self._index_activity(activity)
        logger.debug("Window: [%s] %s - %s", category, info.process_name, info.title[:60])

    def _on_file_change(self, change: FileChange) -> None:
        """Called when a file changes in a watched directory."""
        if change.is_directory:
            return
        title = f"{change.event_type}: {Path(change.path).name}"
        self.db.record_activity(
            activity_type="file_change",
            source="filesystem",
            title=title,
            content=change.path,
            metadata={"event_type": change.event_type, "dest_path": change.dest_path},
            session_id=self.session_id,
        )
        self._index_activity({
            "type": "file_change", "source": "filesystem",
            "title": title, "timestamp": datetime.now().isoformat(),
        })
        logger.debug("File: %s %s", change.event_type, Path(change.path).name)

    def _on_git_event(self, event: GitEvent) -> None:
        """Called when git activity is detected."""
        self.db.record_activity(
            activity_type=f"git_{event.event_type}",
            source=Path(event.repo_path).name,
            title=event.details,
            content=event.branch,
            metadata=event.metadata,
            session_id=self.session_id,
        )
        self._index_activity({
            "type": f"git_{event.event_type}", "source": Path(event.repo_path).name,
            "title": event.details, "timestamp": datetime.now().isoformat(),
        })
        logger.info("Git: [%s] %s on %s", event.event_type, event.details[:60], event.branch)

        # Fire event-triggered agents
        if self._scheduler and event.event_type == "commit":
            self._scheduler.fire_event("git_commit", {
                "repo": event.repo_path,
                "branch": event.branch,
                "details": event.details,
            })

    def _on_clipboard_change(self, event: ClipboardEvent) -> None:
        """Called when clipboard text changes."""
        self.db.record_activity(
            activity_type="clipboard",
            source="clipboard",
            title=f"Copied text ({event.length} chars)",
            content=event.content,
            session_id=self.session_id,
        )
        logger.debug("Clipboard: %d chars", event.length)

    def _on_terminal_command(self, cmd: TerminalCommand) -> None:
        """Called when a new terminal command is detected in history."""
        self.db.record_activity(
            activity_type="terminal",
            source=cmd.shell,
            title=cmd.command[:200],
            content=cmd.command,
            session_id=self.session_id,
        )
        logger.debug("Terminal [%s]: %s", cmd.shell, cmd.command[:60])

    def _send_notification(self, title: str, message: str) -> None:
        """Send a notification via tray or toast, based on config."""
        if self.settings.notifications.toast_notifications:
            try:
                from amars_ai_assistant.ui.notifications import send_toast
                send_toast(title, message)
            except Exception:
                logger.debug("Toast notification failed", exc_info=True)
        if self._tray:
            self._tray.notify(title, message)

    def _get_vector_store(self):
        """Lazy-init and return the vector store."""
        if self._vector_store is None:
            from amars_ai_assistant.storage.vector_store import VectorStore
            project_root = Path(__file__).parent.parent.parent
            vdb_path = project_root / self.settings.storage.vector_db_path
            self._vector_store = VectorStore(vdb_path)
        return self._vector_store

    def search(self, query: str, n_results: int = 10) -> list[dict]:
        """Semantic search over past activities."""
        vs = self._get_vector_store()
        return vs.search(query, n_results=n_results)

    def _setup_scheduler(self) -> None:
        """Configure the APScheduler with schedule-based and event-triggered agents."""
        from amars_ai_assistant.agents.scheduler import AgentScheduler

        self._scheduler = AgentScheduler()

        # Schedule morning briefing and standup at 9:00 AM on weekdays
        self._scheduler.add_daily_job(
            "morning_briefing",
            self._scheduled_agent_run,
            hour=9,
            minute=0,
            kwargs={"agent_name": "morning_briefing"},
        )
        self._scheduler.add_daily_job(
            "standup_summary",
            self._scheduled_agent_run,
            hour=9,
            minute=5,
            kwargs={"agent_name": "standup_summary"},
        )

        # Schedule weekly report on Friday at 5 PM
        self._scheduler.add_weekly_job(
            "weekly_report",
            self._scheduled_agent_run,
            day_of_week="fri",
            hour=17,
            minute=0,
            kwargs={"agent_name": "weekly_report_generator"},
        )

        # Register event-triggered agents
        self._scheduler.register_event_handler(
            "git_commit",
            lambda data: self._scheduled_agent_run("pr_description_writer", **data),
        )

        self._scheduler.start()
        logger.info("Agent scheduler configured")

    def _scheduled_agent_run(self, agent_name: str, **kwargs) -> None:
        """Execute an agent from a schedule or event trigger."""
        if self.settings.llm.primary.provider == "ollama":
            self._ensure_ollama_running()
        try:
            from amars_ai_assistant.agents.factory import AgentFactory

            factory = AgentFactory(db=self.db, max_concurrent=self.settings.agents.max_concurrent)
            run_id = factory.run_agent(agent_name, input_data=kwargs)
            if run_id:
                logger.info("Scheduled agent '%s' started (run=%s)", agent_name, run_id)
                self._send_notification("Agent Started", f"{agent_name} is running")
        except Exception:
            logger.error("Scheduled agent '%s' failed", agent_name, exc_info=True)

    def analyze(self) -> None:
        """Run pattern detection and generate recommendations on current data."""
        if self.settings.llm.primary.provider == "ollama":
            self._ensure_ollama_running()
        console.print("\n[bold cyan]Running analysis...[/bold cyan]\n")

        since = datetime.now() - timedelta(days=7)
        activities = self.db.get_activities(since=since, limit=5000)
        summary = self.db.get_activity_summary(since=since)

        if summary["total"] < 10:
            console.print("[yellow]Not enough data yet. Keep the assistant running to collect activities.[/yellow]")
            console.print(f"Current activity count: {summary['total']}")
            return

        # Detect patterns
        patterns = run_pattern_detection(activities)

        # Save patterns to database
        for p in patterns:
            self.db.save_pattern(
                pattern_type=p["pattern_type"],
                description=p["description"],
                frequency=p.get("frequency", 1),
                confidence=p.get("confidence", 0.0),
                details=json.dumps(p.get("details")) if p.get("details") else None,
            )

        # Show summary
        table = Table(title="Activity Summary (Last 7 Days)")
        table.add_column("Category", style="cyan")
        table.add_column("Count", justify="right", style="green")
        for cat, count in sorted(summary["by_type"].items(), key=lambda x: x[1], reverse=True):
            table.add_row(cat, str(count))
        console.print(table)

        if patterns:
            console.print(f"\n[bold]Detected {len(patterns)} patterns:[/bold]")
            for p in patterns[:10]:
                console.print(f"  • [{p['pattern_type']}] {p['description']}")

        # Try LLM-based recommendations
        console.print("\n[bold cyan]Generating AI recommendations...[/bold cyan]")
        recommendations = analyze_with_llm(summary, patterns, activities[:30])

        if recommendations:
            console.print(f"[green]Generated {len(recommendations)} recommendations:[/green]\n")
            for i, rec in enumerate(recommendations, 1):
                emoji = {"fully_automatable": "🤖", "ai_assisted": "🤝", "needs_human_judgment": "👤"}.get(
                    rec.get("category", ""), "❓"
                )
                console.print(f"  {i}. {emoji} [bold]{rec['title']}[/bold] ({rec['confidence']:.0%})")
                console.print(f"     {rec.get('evidence', '')}")
                console.print(f"     Savings: {rec.get('estimated_savings', 'unknown')}\n")

                # Save to database
                self.db.save_recommendation(
                    title=rec["title"],
                    description=rec.get("action", ""),
                    category=rec["category"],
                    confidence=rec["confidence"],
                    estimated_savings=rec.get("estimated_savings"),
                    evidence=rec.get("evidence"),
                    action=rec.get("action"),
                )
        else:
            console.print("[yellow]LLM unavailable or insufficient data for recommendations.[/yellow]")

        # Generate report
        report = generate_weekly_report(
            recommendations=recommendations,
            activity_summary=summary,
            patterns=patterns,
        )
        report_dir = Path(__file__).parent.parent.parent / "data" / "reports"
        report_dir.mkdir(parents=True, exist_ok=True)
        report_path = report_dir / f"weekly-insights-{datetime.now().strftime('%Y-%m-%d')}.md"
        report_path.write_text(report, encoding="utf-8")
        console.print(f"\n[green]Report saved to:[/green] {report_path}")

        # Notify on completion
        rec_count = len(recommendations) if recommendations else 0
        self._send_notification(
            "Analysis Complete",
            f"Found {len(patterns)} patterns, {rec_count} recommendations",
        )

    def run_agent(self, agent_name: str, **kwargs: str) -> None:
        """Run a specific agent by template name."""
        if self.settings.llm.primary.provider == "ollama":
            self._ensure_ollama_running()
        from amars_ai_assistant.agents.factory import AgentFactory
        from amars_ai_assistant.agents.templates import TEMPLATE_REGISTRY

        if agent_name not in TEMPLATE_REGISTRY:
            console.print(f"[red]Unknown agent: {agent_name}[/red]")
            console.print("Available agents:")
            for name, tmpl in TEMPLATE_REGISTRY.items():
                console.print(f"  • {name} — {tmpl.description}")
            return

        factory = AgentFactory(db=self.db, max_concurrent=self.settings.agents.max_concurrent)
        console.print(f"[bold cyan]Running agent: {agent_name}...[/bold cyan]")

        input_data: dict = dict(kwargs)
        run_id = factory.run_agent(agent_name, input_data=input_data)
        if run_id is None:
            console.print("[red]Failed to start agent.[/red]")
            return

        # Wait for completion (with timeout)
        import threading
        deadline = time.time() + 120  # 2 minute timeout
        while time.time() < deadline:
            run = factory.pool.get_status(run_id)
            if run and run.status.value in ("completed", "failed"):
                break
            time.sleep(1)

        run = factory.pool.get_status(run_id)
        if run is None:
            console.print("[red]Agent run not found.[/red]")
        elif run.status.value == "completed":
            console.print(Panel(run.output or "(no output)", title=f"Agent: {agent_name}", border_style="green"))
        elif run.status.value == "failed":
            console.print(f"[red]Agent failed: {run.error}[/red]")
        else:
            console.print(f"[yellow]Agent still running after timeout (status: {run.status.value})[/yellow]")

    def list_agents(self) -> None:
        """List all available agent templates."""
        from amars_ai_assistant.agents.templates import TEMPLATE_REGISTRY

        table = Table(title="Available Agent Templates")
        table.add_column("Name", style="cyan")
        table.add_column("Description", style="white")
        table.add_column("Tier", justify="center", style="yellow")
        table.add_column("Trigger", style="green")

        for name, tmpl in TEMPLATE_REGISTRY.items():
            trigger = tmpl.schedule or tmpl.trigger_event or "manual"
            table.add_row(name, tmpl.description, str(tmpl.approval_tier.value), trigger)

        console.print(table)

    def profile(self) -> None:
        """Show work profile analysis."""
        from amars_ai_assistant.learning.profile_builder import build_full_profile

        since = datetime.now() - timedelta(days=30)
        activities = self.db.get_activities(since=since, limit=10000)

        if len(activities) < 20:
            console.print("[yellow]Not enough data for a work profile. Keep the assistant running.[/yellow]")
            return

        profile_data = build_full_profile(activities)

        console.print(Panel("[bold]Work Profile (Last 30 Days)[/bold]", border_style="blue"))

        # Peak hours
        peak = profile_data["daily"].get("peak_hours", [])
        if peak:
            console.print(f"\n[cyan]Peak productive hours:[/cyan] {', '.join(f'{h}:00' for h in peak)}")

        # Task durations
        durations = profile_data.get("task_durations", {})
        if durations:
            console.print("\n[cyan]Average time per activity type:[/cyan]")
            for cat, avg in sorted(durations.items(), key=lambda x: x[1], reverse=True):
                console.print(f"  • {cat}: {avg:.1f} min")

        # Weekly profile
        weekly = profile_data["weekly"].get("daily_breakdown", {})
        if weekly:
            console.print(f"\n[cyan]Busiest day:[/cyan] {profile_data['weekly'].get('busiest_day', 'N/A')}")
            table = Table(title="Weekly Activity Pattern")
            table.add_column("Day", style="cyan")
            table.add_column("Activities", justify="right")
            table.add_column("Primary", style="green")
            for day, data in weekly.items():
                table.add_row(day, str(data["total_activities"]), data["primary_activity"])
            console.print(table)

        # Focus sessions
        sessions = profile_data.get("focus_sessions", [])
        if sessions:
            console.print(f"\n[cyan]Focus sessions detected:[/cyan] {len(sessions)}")
            for s in sessions[:5]:
                console.print(f"  • {s['category']} — {s['duration_minutes']:.0f} min ({s['activity_count']} activities)")

    def status(self) -> None:
        """Show current status and activity counts."""
        total = self.db.get_activity_count()
        today = self.db.get_activity_count(since=datetime.now().replace(hour=0, minute=0, second=0))
        week = self.db.get_activity_count(since=datetime.now() - timedelta(days=7))

        panel = Panel(
            f"[bold]{self.settings.assistant_name}[/bold]\n\n"
            f"Activities tracked today: [cyan]{today}[/cyan]\n"
            f"Activities this week: [cyan]{week}[/cyan]\n"
            f"Total activities: [cyan]{total}[/cyan]\n\n"
            f"Window monitor: {'[green]running[/green]' if self.window_monitor.is_running else '[red]stopped[/red]'}\n"
            f"File watcher: {'[green]running[/green]' if self.file_watcher.is_running else '[red]stopped[/red]'}\n"
            f"Git monitor: {'[green]running[/green]' if self.git_monitor.is_running else '[red]stopped[/red]'}\n"
            f"Clipboard: {'[green]running[/green]' if self.clipboard_monitor.is_running else '[red]stopped[/red]'}\n"
            f"Terminal logger: {'[green]running[/green]' if self.terminal_logger.is_running else '[red]stopped[/red]'}\n"
            f"Scheduler: {'[green]running[/green]' if self._scheduler and self._scheduler.is_running else '[red]stopped[/red]'}\n"
            f"System tray: {'[green]running[/green]' if self._tray and self._tray.is_running else '[red]stopped[/red]'}",
            title="Status",
            border_style="blue",
        )
        console.print(panel)

    def start(self) -> None:
        """Start the assistant — begins observing and runs until interrupted."""
        self._running = True
        self.session_id = self.db.start_session()

        console.print(Panel(
            f"[bold green]{self.settings.assistant_name}[/bold green]\n"
            f"Session #{self.session_id} started\n"
            f"Press Ctrl+C to stop",
            border_style="green",
        ))

        # Start observers
        if self.settings.observer.enabled:
            self.window_monitor.start()
            self.file_watcher.start()
            self.git_monitor.start()

            # Clipboard monitor (if enabled in config)
            if self.settings.observer.clipboard_monitoring:
                self.clipboard_monitor.start()

            # Terminal logger
            self.terminal_logger.start()

        # Agent scheduler
        self._setup_scheduler()

        # System tray (if enabled in config)
        if self.settings.notifications.system_tray:
            try:
                from amars_ai_assistant.ui.system_tray import SystemTray
                self._tray = SystemTray(
                    name=self.settings.assistant_name,
                    on_stop=self.stop,
                    on_status=self.status,
                    on_analyze=self.analyze,
                    on_profile=self.profile,
                    on_dashboard=self._launch_dashboard,
                    on_chat=self._launch_chat,
                    on_agents=self.list_agents,
                    on_index=self._launch_index,
                    on_quit=lambda: (self.stop(), sys.exit(0)),
                )
                self._tray.start()
            except Exception:
                logger.warning("System tray unavailable", exc_info=True)

        # Handle shutdown
        def _shutdown(sig, frame):
            console.print("\n[yellow]Shutting down...[/yellow]")
            self.stop()
            sys.exit(0)

        signal.signal(signal.SIGINT, _shutdown)
        signal.signal(signal.SIGTERM, _shutdown)

        # Keep alive
        try:
            while self._running:
                time.sleep(1)
        except KeyboardInterrupt:
            self.stop()

    def stop(self) -> None:
        """Stop all observers and end the session."""
        self._running = False
        self.window_monitor.stop()
        self.file_watcher.stop()
        self.git_monitor.stop()
        self.clipboard_monitor.stop()
        self.terminal_logger.stop()

        if self._scheduler:
            self._scheduler.stop()
        if self._tray:
            self._tray.stop()

        # Clean up vector store
        if self._vector_store is not None:
            try:
                self._vector_store = None
            except Exception:
                logger.debug("Vector store cleanup failed", exc_info=True)

        # Clean up LLM client
        try:
            from amars_ai_assistant.llm_client import get_primary_client
            client = get_primary_client()
            client.close()
        except Exception:
            logger.debug("LLM client cleanup failed", exc_info=True)

        if self.session_id:
            count = self.db.get_activity_count(since=datetime.now().replace(hour=0, minute=0, second=0))
            self.db.end_session(self.session_id, f"Recorded {count} activities")
            console.print(f"[green]Session #{self.session_id} ended. {count} activities recorded today.[/green]")

        self.db.close()

    def _launch_dashboard(self) -> None:
        """Launch the Streamlit dashboard in a subprocess."""
        dashboard_path = Path(__file__).parent / "ui" / "dashboard.py"
        subprocess.Popen(
            [sys.executable, "-m", "streamlit", "run", str(dashboard_path), "--server.port=8501"],
        )
        logger.info("Dashboard launched at http://localhost:8501")

    def _is_ollama_running(self) -> bool:
        """Check if Ollama is listening on port 11434."""
        import socket

        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            sock.settimeout(1)
            sock.connect(("127.0.0.1", 11434))
            sock.close()
            return True
        except (ConnectionRefusedError, OSError):
            sock.close()
            return False

    def _ensure_ollama_running(self) -> bool:
        """Start Ollama server if not already running. Returns True if we started it."""
        if self._is_ollama_running():
            logger.debug("Ollama already running on port 11434")
            return False

        # Discover Ollama binary dynamically
        ollama_exe = shutil.which("ollama")
        if not ollama_exe:
            # Check common install locations on Windows
            local_app = os.environ.get("LOCALAPPDATA", "")
            if local_app:
                candidate = Path(local_app) / "Programs" / "Ollama" / "ollama.exe"
                if candidate.exists():
                    ollama_exe = str(candidate)

        if not ollama_exe:
            logger.warning("Could not find Ollama on PATH or in common install locations")
            return False

        try:
            subprocess.Popen(
                [ollama_exe, "serve"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=0x00000008,  # DETACHED_PROCESS
            )
            logger.info("Started Ollama server from %s", ollama_exe)

            # Poll health endpoint instead of blind sleep
            for _ in range(20):  # up to 10 seconds
                time.sleep(0.5)
                if self._is_ollama_running():
                    return True
            logger.warning("Ollama started but not responding after 10s")
            return True
        except FileNotFoundError:
            logger.warning("Could not start Ollama")
            return False

    @staticmethod
    def _stop_ollama() -> None:
        """Stop the Ollama server process."""
        try:
            subprocess.run(
                ["taskkill", "/f", "/im", "ollama.exe"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            # Also kill the runner process
            subprocess.run(
                ["taskkill", "/f", "/im", "ollama_llama_server.exe"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            logger.info("Ollama server stopped")
        except Exception:
            logger.debug("Failed to stop Ollama", exc_info=True)

    def _launch_chat(self) -> None:
        """Ensure Ollama is running, then open an interactive chat in a new terminal."""
        self._ensure_ollama_running()
        project_root = Path(__file__).parent.parent.parent
        # Use %~dp0 for portable path resolution in the batch file
        batch = '@echo off\ntitle Amars AI Chat\ncall "%~dp0..\\.venv\\Scripts\\activate.bat"\namar-assist chat\n'
        batch_path = project_root / "scripts" / "_chat.bat"
        batch_path.parent.mkdir(parents=True, exist_ok=True)
        batch_path.write_text(batch)
        subprocess.Popen(
            ["cmd", "/c", "start", "", str(batch_path)],
            cwd=str(project_root),
        )
        logger.info("Chat window launched")

    def _launch_index(self) -> None:
        """Index recent activities into the vector store."""
        _run_index(self, days=30)
        self._send_notification("Index Complete", "Activities indexed into vector store")


def main() -> None:
    """CLI entry point."""
    import argparse

    parser = argparse.ArgumentParser(
        prog="amar-assist",
        description="Amar's AI Assistant - Personal AI Work Assistant",
    )
    subparsers = parser.add_subparsers(dest="command")

    # start
    subparsers.add_parser("start", help="Start the assistant (default)")

    # status
    subparsers.add_parser("status", help="Show current status and activity counts")

    # analyze
    subparsers.add_parser("analyze", help="Run pattern detection and generate recommendations")

    # dashboard
    subparsers.add_parser("dashboard", help="Launch the Streamlit dashboard")

    # agents
    agent_parser = subparsers.add_parser("agent", help="Run an agent by template name")
    agent_parser.add_argument("agent_name", nargs="?", default=None, help="Agent template name")
    agent_parser.add_argument("--repo", type=str, default=".", help="Repository path (for git-based agents)")
    agent_parser.add_argument("--base-branch", type=str, default="main", help="Base branch for PR agent")

    # list agents
    subparsers.add_parser("agents", help="List all available agent templates")

    # profile
    subparsers.add_parser("profile", help="Show work profile analysis")

    # search (semantic)
    search_parser = subparsers.add_parser("search", help="Semantic search over past activities")
    search_parser.add_argument("query", nargs="+", help="Search query")
    search_parser.add_argument("-n", "--results", type=int, default=10, help="Number of results")

    # chat
    subparsers.add_parser("chat", help="Interactive chat with the assistant about your work")

    # index (backfill vector store)
    index_parser = subparsers.add_parser("index", help="Index past activities into vector store for semantic search")
    index_parser.add_argument("--days", type=int, default=30, help="How many days of history to index")

    parser.add_argument(
        "--config",
        type=str,
        default=None,
        help="Path to settings.yaml",
    )

    args = parser.parse_args()

    if args.config:
        from amars_ai_assistant import config as cfg_module
        cfg_module._settings = load_settings(args.config)

    assistant = Assistant()

    command = args.command or "start"

    if command == "start":
        assistant.start()
    elif command == "status":
        assistant.status()
    elif command == "analyze":
        assistant.analyze()
    elif command == "dashboard":
        import subprocess
        import sys
        dashboard_path = Path(__file__).parent / "ui" / "dashboard.py"
        console.print("[bold cyan]Launching dashboard...[/bold cyan]")
        subprocess.run([sys.executable, "-m", "streamlit", "run", str(dashboard_path), "--server.port=8501"])
    elif command == "agent":
        if args.agent_name is None:
            assistant.list_agents()
        else:
            assistant.run_agent(args.agent_name, repo_path=args.repo, base_branch=args.base_branch)
    elif command == "agents":
        assistant.list_agents()
    elif command == "profile":
        assistant.profile()
    elif command == "search":
        query_text = " ".join(args.query)
        console.print(f"[bold cyan]Searching for:[/bold cyan] {query_text}\n")
        results = assistant.search(query_text, n_results=args.results)
        if results:
            table = Table(title=f"Search Results ({len(results)})")
            table.add_column("#", style="dim", width=3)
            table.add_column("Type", style="cyan")
            table.add_column("Source", style="green")
            table.add_column("Content", style="white")
            table.add_column("Score", justify="right", style="yellow")
            for i, hit in enumerate(results, 1):
                meta = hit.get("metadata", {})
                score = f"{1 - hit['distance']:.2f}"
                table.add_row(str(i), meta.get("type", ""), meta.get("source", ""), hit["document"][:100], score)
            console.print(table)
        else:
            console.print("[yellow]No results found. Index activities first by running the assistant.[/yellow]")
    elif command == "chat":
        _run_chat(assistant)
    elif command == "index":
        _run_index(assistant, days=args.days)


def _run_chat(assistant: Assistant) -> None:
    """Interactive chat loop with the assistant."""
    import warnings

    warnings.filterwarnings("ignore", message=".*Pydantic V1.*Python 3.14.*")

    from amars_ai_assistant.llm_client import get_primary_client

    # Start Ollama if needed, track whether we own it
    we_started_ollama = assistant._ensure_ollama_running()

    console.print(Panel(
        "[bold]Chat with your AI Assistant[/bold]\n"
        "Ask questions about your work patterns, activities, and productivity.\n"
        "Type 'quit' or 'exit' to leave.",
        border_style="cyan",
    ))

    try:
        llm = get_primary_client()
    except Exception:
        console.print("[red]LLM not available. Start Ollama or configure an LLM provider.[/red]")
        return

    while True:
        try:
            user_input = console.input("[bold cyan]You:[/bold cyan] ")
        except (EOFError, KeyboardInterrupt):
            break

        if user_input.strip().lower() in ("quit", "exit", "q"):
            break

        if not user_input.strip():
            continue

        # Build context from DB
        since = datetime.now() - timedelta(days=7)
        summary = assistant.db.get_activity_summary(since=since)
        recent = assistant.db.get_activities(since=since, limit=20)
        recent_text = "\n".join(
            f"  - [{a['type']}] {a['source']}: {a.get('title', '')}" for a in recent[:10]
        )

        # Try semantic search for relevant context
        search_context = ""
        try:
            hits = assistant.search(user_input, n_results=5)
            if hits:
                search_context = "\n\nRelevant past activities:\n" + "\n".join(
                    f"  - {h['document']}" for h in hits
                )
        except Exception:
            pass

        system_prompt = (
            f"You are {assistant.settings.assistant_name}, a personal AI work assistant. "
            f"Answer questions about the user's work patterns, productivity, and activities. "
            f"Be concise and helpful.\n\n"
            f"Current activity summary (last 7 days):\n"
            f"  Total activities: {summary['total']}\n"
            f"  By type: {summary['by_type']}\n"
            f"  By source: {summary['by_source']}\n\n"
            f"Recent activities:\n{recent_text}"
            f"{search_context}"
        )

        try:
            response = llm.chat(user_input, system=system_prompt)
            console.print(f"\n[bold green]Assistant:[/bold green] {response}\n")
        except Exception as e:
            console.print(f"[red]Error: {e}[/red]\n")

    # Stop Ollama if we started it for this chat session
    if we_started_ollama:
        console.print("[dim]Stopping Ollama...[/dim]")
        assistant._stop_ollama()
    console.print("[dim]Chat ended.[/dim]")


def _run_index(assistant: Assistant, days: int = 30) -> None:
    """Backfill the vector store with historical activities."""
    if assistant.settings.llm.embeddings.provider == "ollama":
        assistant._ensure_ollama_running()
    since = datetime.now() - timedelta(days=days)
    activities = assistant.db.get_activities(since=since, limit=50000)

    if not activities:
        console.print("[yellow]No activities found to index.[/yellow]")
        return

    console.print(f"[bold cyan]Indexing {len(activities)} activities from the last {days} days...[/bold cyan]")

    try:
        vs = assistant._get_vector_store()
        added = vs.add_activities(activities)
        console.print(f"[green]Indexed {added} activities into vector store ({vs.count} total).[/green]")
    except Exception as e:
        console.print(f"[red]Indexing failed: {e}[/red]")


if __name__ == "__main__":
    main()
