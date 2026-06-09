"""Agent scheduler — APScheduler-based scheduling for recurring and event-triggered agents."""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any, Callable

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

logger = logging.getLogger(__name__)


class AgentScheduler:
    """Manages scheduled and event-triggered agent execution."""

    def __init__(self) -> None:
        self._scheduler = BackgroundScheduler(daemon=True)
        self._event_handlers: dict[str, list[Callable]] = {}

    def add_daily_job(
        self,
        job_id: str,
        func: Callable,
        hour: int = 9,
        minute: int = 0,
        kwargs: dict[str, Any] | None = None,
    ) -> None:
        """Schedule a job to run daily at a specific time."""
        self._scheduler.add_job(
            func,
            CronTrigger(hour=hour, minute=minute),
            id=job_id,
            replace_existing=True,
            kwargs=kwargs or {},
        )
        logger.info("Scheduled daily job '%s' at %02d:%02d", job_id, hour, minute)

    def add_weekly_job(
        self,
        job_id: str,
        func: Callable,
        day_of_week: str = "fri",
        hour: int = 17,
        minute: int = 0,
        kwargs: dict[str, Any] | None = None,
    ) -> None:
        """Schedule a job to run weekly on a specific day and time."""
        self._scheduler.add_job(
            func,
            CronTrigger(day_of_week=day_of_week, hour=hour, minute=minute),
            id=job_id,
            replace_existing=True,
            kwargs=kwargs or {},
        )
        logger.info("Scheduled weekly job '%s' on %s at %02d:%02d", job_id, day_of_week, hour, minute)

    def register_event_handler(self, event_type: str, handler: Callable) -> None:
        """Register a handler for a specific event type (e.g., 'git_commit')."""
        if event_type not in self._event_handlers:
            self._event_handlers[event_type] = []
        self._event_handlers[event_type].append(handler)
        logger.info("Registered event handler for '%s'", event_type)

    def fire_event(self, event_type: str, event_data: dict[str, Any] | None = None) -> None:
        """Fire an event, triggering all registered handlers."""
        handlers = self._event_handlers.get(event_type, [])
        for handler in handlers:
            try:
                handler(event_data or {})
            except Exception:
                logger.error("Event handler failed for '%s'", event_type, exc_info=True)

    def start(self) -> None:
        """Start the scheduler."""
        if not self._scheduler.running:
            self._scheduler.start()
            logger.info("Agent scheduler started with %d jobs", len(self._scheduler.get_jobs()))

    def stop(self) -> None:
        """Stop the scheduler."""
        if self._scheduler.running:
            self._scheduler.shutdown(wait=False)
            logger.info("Agent scheduler stopped")

    def get_scheduled_jobs(self) -> list[dict[str, Any]]:
        """List all scheduled jobs."""
        jobs = []
        for job in self._scheduler.get_jobs():
            try:
                next_run = str(job.next_run_time) if job.next_run_time else "pending"
            except (AttributeError, Exception):
                next_run = "pending"
            jobs.append({
                "id": job.id,
                "next_run": next_run,
                "trigger": str(job.trigger),
            })
        return jobs

    @property
    def is_running(self) -> bool:
        return self._scheduler.running
