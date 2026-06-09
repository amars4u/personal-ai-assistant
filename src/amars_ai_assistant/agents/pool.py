"""Agent execution pool — manages running agents and their lifecycle."""

from __future__ import annotations

import logging
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Callable

logger = logging.getLogger(__name__)


class AgentStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass
class AgentRun:
    """Represents a single agent execution."""
    id: int
    agent_name: str
    input_data: dict[str, Any]
    status: AgentStatus = AgentStatus.PENDING
    output: str | None = None
    error: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    recommendation_id: int | None = None


class ExecutionPool:
    """Manages concurrent agent execution with limits and lifecycle tracking."""

    MAX_HISTORY = 200  # Cap history to prevent unbounded memory growth

    def __init__(
        self,
        max_concurrent: int = 3,
        on_complete: Callable[[AgentRun], None] | None = None,
    ) -> None:
        self.max_concurrent = max_concurrent
        self.on_complete = on_complete

        self._queue: deque[tuple[AgentRun, Callable[[dict[str, Any]], str]]] = deque()
        self._active: dict[int, threading.Thread] = {}
        self._history: deque[AgentRun] = deque(maxlen=self.MAX_HISTORY)
        self._lock = threading.Lock()
        self._next_id = 1

    def submit(
        self,
        agent_name: str,
        execute_fn: Callable[[dict[str, Any]], str],
        input_data: dict[str, Any],
        recommendation_id: int | None = None,
    ) -> int:
        """Submit an agent for execution. Returns the run ID."""
        with self._lock:
            run_id = self._next_id
            self._next_id += 1

        run = AgentRun(
            id=run_id,
            agent_name=agent_name,
            input_data=input_data,
            recommendation_id=recommendation_id,
        )

        with self._lock:
            if len(self._active) < self.max_concurrent:
                self._start_run(run, execute_fn)
            else:
                self._queue.append((run, execute_fn))
                logger.info("Agent '%s' queued (run #%d), pool full", agent_name, run_id)

        return run_id

    def _start_run(self, run: AgentRun, execute_fn: Callable[[dict[str, Any]], str]) -> None:
        run.status = AgentStatus.RUNNING
        run.started_at = datetime.now()

        def _worker() -> None:
            try:
                result = execute_fn(run.input_data)
                run.output = result
                run.status = AgentStatus.COMPLETED
            except Exception as e:
                run.error = str(e)
                run.status = AgentStatus.FAILED
                logger.error("Agent '%s' (run #%d) failed: %s", run.agent_name, run.id, e)
            finally:
                run.completed_at = datetime.now()
                with self._lock:
                    self._active.pop(run.id, None)
                    self._history.append(run)
                if self.on_complete:
                    self.on_complete(run)
                self._process_queue()

        thread = threading.Thread(target=_worker, daemon=True, name=f"Agent-{run.agent_name}-{run.id}")
        self._active[run.id] = thread
        thread.start()
        logger.info("Agent '%s' started (run #%d)", run.agent_name, run.id)

    def _process_queue(self) -> None:
        """Start queued agents if capacity is available."""
        with self._lock:
            while self._queue and len(self._active) < self.max_concurrent:
                queued_run, queued_fn = self._queue.popleft()
                self._start_run(queued_run, queued_fn)

    def get_status(self, run_id: int) -> AgentRun | None:
        """Get the status of a specific run."""
        with self._lock:
            for run in self._history:
                if run.id == run_id:
                    return run
            for qrun, _ in self._queue:
                if qrun.id == run_id:
                    return qrun
        return None

    def get_active_runs(self) -> list[AgentRun]:
        """Get currently running agents."""
        with self._lock:
            active = [r for r in self._history if r.status == AgentStatus.RUNNING]
            queued = [run for run, _ in self._queue]
            return active + queued

    def get_history(self, limit: int = 20) -> list[AgentRun]:
        """Get recent execution history."""
        with self._lock:
            items = list(self._history)
            return list(reversed(items[-limit:]))

    @property
    def active_count(self) -> int:
        with self._lock:
            return len(self._active)

    @property
    def queue_size(self) -> int:
        with self._lock:
            return len(self._queue)
