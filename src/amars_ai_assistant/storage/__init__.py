"""Database storage for activity tracking."""

from __future__ import annotations

import sqlite3
import json
import threading
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any


class ActivityDatabase:
    """SQLite database for storing observed activities."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn: sqlite3.Connection | None = None
        self._lock = threading.Lock()
        self._init_db()

    def _get_conn(self) -> sqlite3.Connection:
        if self._conn is None:
            self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
            self._conn.row_factory = sqlite3.Row
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute("PRAGMA foreign_keys=ON")
        return self._conn

    def _init_db(self) -> None:
        conn = self._get_conn()
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS activities (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                type TEXT NOT NULL,
                source TEXT NOT NULL,
                title TEXT,
                content TEXT,
                metadata TEXT,
                session_id INTEGER,
                FOREIGN KEY (session_id) REFERENCES sessions(id)
            );

            CREATE TABLE IF NOT EXISTS sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                start_time TEXT NOT NULL,
                end_time TEXT,
                summary TEXT
            );

            CREATE TABLE IF NOT EXISTS patterns (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                detected_at TEXT NOT NULL,
                pattern_type TEXT NOT NULL,
                description TEXT NOT NULL,
                frequency INTEGER DEFAULT 1,
                confidence REAL DEFAULT 0.0,
                details TEXT,
                status TEXT DEFAULT 'active'
            );

            CREATE TABLE IF NOT EXISTS recommendations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,
                title TEXT NOT NULL,
                description TEXT NOT NULL,
                category TEXT NOT NULL,
                confidence REAL NOT NULL,
                estimated_savings TEXT,
                evidence TEXT,
                action TEXT,
                status TEXT DEFAULT 'pending',
                user_response TEXT
            );

            CREATE TABLE IF NOT EXISTS agent_executions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                agent_name TEXT NOT NULL,
                started_at TEXT NOT NULL,
                completed_at TEXT,
                status TEXT DEFAULT 'running',
                input_data TEXT,
                output_data TEXT,
                error TEXT,
                recommendation_id INTEGER,
                FOREIGN KEY (recommendation_id) REFERENCES recommendations(id)
            );

            CREATE INDEX IF NOT EXISTS idx_activities_timestamp ON activities(timestamp);
            CREATE INDEX IF NOT EXISTS idx_activities_type ON activities(type);
            CREATE INDEX IF NOT EXISTS idx_activities_source ON activities(source);
            CREATE INDEX IF NOT EXISTS idx_sessions_start ON sessions(start_time);
            CREATE INDEX IF NOT EXISTS idx_patterns_status ON patterns(status);
            CREATE INDEX IF NOT EXISTS idx_recommendations_status ON recommendations(status);
        """)
        conn.commit()

    def record_activity(
        self,
        activity_type: str,
        source: str,
        title: str | None = None,
        content: str | None = None,
        metadata: dict[str, Any] | None = None,
        session_id: int | None = None,
    ) -> int:
        """Record a single activity event."""
        with self._lock:
            conn = self._get_conn()
            cursor = conn.execute(
                """INSERT INTO activities (timestamp, type, source, title, content, metadata, session_id)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (
                    datetime.now().isoformat(),
                    activity_type,
                    source,
                    title,
                    content,
                    json.dumps(metadata) if metadata else None,
                    session_id,
                ),
            )
            conn.commit()
            return cursor.lastrowid

    def start_session(self) -> int:
        """Start a new work session and return its ID."""
        with self._lock:
            conn = self._get_conn()
            cursor = conn.execute(
                "INSERT INTO sessions (start_time) VALUES (?)",
                (datetime.now().isoformat(),),
            )
            conn.commit()
            return cursor.lastrowid

    def end_session(self, session_id: int, summary: str | None = None) -> None:
        """End a work session."""
        with self._lock:
            conn = self._get_conn()
            conn.execute(
                "UPDATE sessions SET end_time = ?, summary = ? WHERE id = ?",
                (datetime.now().isoformat(), summary, session_id),
            )
            conn.commit()

    def get_activities(
        self,
        since: datetime | None = None,
        until: datetime | None = None,
        activity_type: str | None = None,
        source: str | None = None,
        limit: int = 1000,
    ) -> list[dict[str, Any]]:
        """Query activities with optional filters."""
        conn = self._get_conn()
        conditions = []
        params: list[Any] = []

        if since:
            conditions.append("timestamp >= ?")
            params.append(since.isoformat())
        if until:
            conditions.append("timestamp <= ?")
            params.append(until.isoformat())
        if activity_type:
            conditions.append("type = ?")
            params.append(activity_type)
        if source:
            conditions.append("source = ?")
            params.append(source)

        where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        query = f"SELECT * FROM activities {where} ORDER BY timestamp DESC LIMIT ?"
        params.append(limit)

        rows = conn.execute(query, params).fetchall()
        return [dict(row) for row in rows]

    def get_activity_count(self, since: datetime | None = None) -> int:
        """Get count of activities, optionally since a given time."""
        conn = self._get_conn()
        if since:
            row = conn.execute(
                "SELECT COUNT(*) as cnt FROM activities WHERE timestamp >= ?",
                (since.isoformat(),),
            ).fetchone()
        else:
            row = conn.execute("SELECT COUNT(*) as cnt FROM activities").fetchone()
        return row["cnt"]

    def get_activity_summary(self, since: datetime | None = None) -> dict[str, Any]:
        """Get a summary of activities by type and source."""
        conn = self._get_conn()
        where = ""
        params: list[Any] = []
        if since:
            where = "WHERE timestamp >= ?"
            params.append(since.isoformat())

        by_type = conn.execute(
            f"SELECT type, COUNT(*) as cnt FROM activities {where} GROUP BY type ORDER BY cnt DESC",
            params,
        ).fetchall()

        by_source = conn.execute(
            f"SELECT source, COUNT(*) as cnt FROM activities {where} GROUP BY source ORDER BY cnt DESC",
            params,
        ).fetchall()

        total = conn.execute(
            f"SELECT COUNT(*) as cnt FROM activities {where}", params
        ).fetchone()

        return {
            "total": total["cnt"],
            "by_type": {row["type"]: row["cnt"] for row in by_type},
            "by_source": {row["source"]: row["cnt"] for row in by_source},
        }

    def save_recommendation(
        self,
        title: str,
        description: str,
        category: str,
        confidence: float,
        estimated_savings: str | None = None,
        evidence: str | None = None,
        action: str | None = None,
    ) -> int:
        """Save a recommendation."""
        conn = self._get_conn()
        cursor = conn.execute(
            """INSERT INTO recommendations (created_at, title, description, category, confidence,
               estimated_savings, evidence, action) VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (datetime.now().isoformat(), title, description, category, confidence,
             estimated_savings, evidence, action),
        )
        conn.commit()
        return cursor.lastrowid

    def save_pattern(
        self,
        pattern_type: str,
        description: str,
        frequency: int = 1,
        confidence: float = 0.0,
        details: str | None = None,
    ) -> int:
        """Save a detected pattern."""
        with self._lock:
            conn = self._get_conn()
            cursor = conn.execute(
                """INSERT INTO patterns (detected_at, pattern_type, description, frequency, confidence, details)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (datetime.now().isoformat(), pattern_type, description, frequency, confidence, details),
            )
            conn.commit()
            return cursor.lastrowid

    def get_recommendations(
        self, status: str | None = None, limit: int = 20,
    ) -> list[dict[str, Any]]:
        """Get recommendations, optionally filtered by status."""
        conn = self._get_conn()
        if status:
            rows = conn.execute(
                "SELECT * FROM recommendations WHERE status = ? ORDER BY created_at DESC LIMIT ?",
                (status, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM recommendations ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(row) for row in rows]

    def update_recommendation_status(
        self, rec_id: int, status: str, user_response: str | None = None,
    ) -> None:
        """Update a recommendation's status (accepted, dismissed, etc.)."""
        with self._lock:
            conn = self._get_conn()
            conn.execute(
                "UPDATE recommendations SET status = ?, user_response = ? WHERE id = ?",
                (status, user_response, rec_id),
            )
            conn.commit()

    def record_agent_execution(
        self,
        agent_name: str,
        status: str = "running",
        input_data: str | None = None,
        output_data: str | None = None,
        error: str | None = None,
        recommendation_id: int | None = None,
    ) -> int:
        """Record an agent execution."""
        with self._lock:
            conn = self._get_conn()
            cursor = conn.execute(
                """INSERT INTO agent_executions
                   (agent_name, started_at, status, input_data, output_data, error, recommendation_id)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (agent_name, datetime.now().isoformat(), status, input_data, output_data, error, recommendation_id),
            )
            conn.commit()
            return cursor.lastrowid

    def get_agent_executions(self, limit: int = 20) -> list[dict[str, Any]]:
        """Get recent agent executions."""
        conn = self._get_conn()
        rows = conn.execute(
            "SELECT * FROM agent_executions ORDER BY started_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [dict(row) for row in rows]

    def purge_old_data(self, retention_days: int) -> int:
        """Delete activities older than retention_days. Returns count deleted."""
        conn = self._get_conn()
        cutoff = (datetime.now() - timedelta(days=retention_days)).isoformat()
        cursor = conn.execute("DELETE FROM activities WHERE timestamp < ?", (cutoff,))
        conn.commit()
        return cursor.rowcount

    def close(self) -> None:
        """Close the database connection."""
        if self._conn:
            self._conn.close()
            self._conn = None
