"""Tests for agent scheduler."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from amars_ai_assistant.agents.scheduler import AgentScheduler


class TestAgentScheduler:
    """Tests for the AgentScheduler class."""

    def test_init(self):
        scheduler = AgentScheduler()
        assert not scheduler.is_running
        assert scheduler._event_handlers == {}

    def test_start_stop(self):
        scheduler = AgentScheduler()
        scheduler.start()
        assert scheduler.is_running
        scheduler.stop()
        assert not scheduler.is_running

    def test_add_daily_job(self):
        scheduler = AgentScheduler()
        func = MagicMock()
        scheduler.add_daily_job("test_daily", func, hour=9, minute=30)
        jobs = scheduler.get_scheduled_jobs()
        assert len(jobs) == 1
        assert jobs[0]["id"] == "test_daily"

    def test_add_weekly_job(self):
        scheduler = AgentScheduler()
        func = MagicMock()
        scheduler.add_weekly_job("test_weekly", func, day_of_week="mon", hour=10)
        jobs = scheduler.get_scheduled_jobs()
        assert len(jobs) == 1
        assert jobs[0]["id"] == "test_weekly"

    def test_event_handler_registration(self):
        scheduler = AgentScheduler()
        handler = MagicMock()
        scheduler.register_event_handler("git_commit", handler)
        assert "git_commit" in scheduler._event_handlers
        assert len(scheduler._event_handlers["git_commit"]) == 1

    def test_fire_event(self):
        scheduler = AgentScheduler()
        handler = MagicMock()
        scheduler.register_event_handler("git_commit", handler)

        scheduler.fire_event("git_commit", {"repo": "/test"})
        handler.assert_called_once_with({"repo": "/test"})

    def test_fire_event_no_handlers(self):
        scheduler = AgentScheduler()
        # Should not raise
        scheduler.fire_event("unknown_event", {"data": "test"})

    def test_fire_event_handler_error(self):
        scheduler = AgentScheduler()
        handler = MagicMock(side_effect=RuntimeError("boom"))
        scheduler.register_event_handler("test", handler)
        # Should not raise, error is logged
        scheduler.fire_event("test")

    def test_multiple_event_handlers(self):
        scheduler = AgentScheduler()
        h1 = MagicMock()
        h2 = MagicMock()
        scheduler.register_event_handler("git_commit", h1)
        scheduler.register_event_handler("git_commit", h2)

        scheduler.fire_event("git_commit", {})
        h1.assert_called_once()
        h2.assert_called_once()

    def test_get_scheduled_jobs_empty(self):
        scheduler = AgentScheduler()
        assert scheduler.get_scheduled_jobs() == []
