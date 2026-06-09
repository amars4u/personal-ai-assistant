"""Tests for activity database storage."""

import tempfile
from datetime import datetime, timedelta
from pathlib import Path

from amars_ai_assistant.storage import ActivityDatabase


def _make_db() -> ActivityDatabase:
    tmp = tempfile.mktemp(suffix=".db")
    return ActivityDatabase(tmp)


def test_record_and_retrieve_activity():
    db = _make_db()
    try:
        db.record_activity(activity_type="coding", source="Code.exe", title="main.py")
        activities = db.get_activities()
        assert len(activities) == 1
        assert activities[0]["type"] == "coding"
        assert activities[0]["source"] == "Code.exe"
        assert activities[0]["title"] == "main.py"
    finally:
        db.close()


def test_session_lifecycle():
    db = _make_db()
    try:
        sid = db.start_session()
        assert sid > 0
        db.record_activity(activity_type="coding", source="Code.exe", title="test", session_id=sid)
        db.end_session(sid, summary="Test session")
    finally:
        db.close()


def test_activity_count():
    db = _make_db()
    try:
        for i in range(5):
            db.record_activity(activity_type="coding", source="Code.exe", title=f"file{i}.py")
        assert db.get_activity_count() == 5
    finally:
        db.close()


def test_activity_summary():
    db = _make_db()
    try:
        db.record_activity(activity_type="coding", source="Code.exe", title="a.py")
        db.record_activity(activity_type="coding", source="Code.exe", title="b.py")
        db.record_activity(activity_type="research", source="msedge.exe", title="docs")
        summary = db.get_activity_summary()
        assert summary["total"] == 3
        assert summary["by_type"]["coding"] == 2
        assert summary["by_type"]["research"] == 1
    finally:
        db.close()


def test_save_recommendation():
    db = _make_db()
    try:
        rec_id = db.save_recommendation(
            title="Automate PR descriptions",
            description="You write many PRs",
            category="fully_automatable",
            confidence=0.9,
            estimated_savings="4 hours/month",
        )
        assert rec_id > 0
    finally:
        db.close()


def test_filter_by_type():
    db = _make_db()
    try:
        db.record_activity(activity_type="coding", source="Code.exe", title="a")
        db.record_activity(activity_type="meeting", source="Teams.exe", title="b")
        coding = db.get_activities(activity_type="coding")
        assert len(coding) == 1
        assert coding[0]["type"] == "coding"
    finally:
        db.close()


def test_save_and_get_pattern():
    db = _make_db()
    try:
        pat_id = db.save_pattern(
            pattern_type="repetitive_task",
            description="main.py opened 20 times",
            frequency=20,
            confidence=0.85,
        )
        assert pat_id > 0
    finally:
        db.close()


def test_get_recommendations_filtered():
    db = _make_db()
    try:
        db.save_recommendation(title="Rec A", description="desc", category="fully_automatable", confidence=0.9)
        db.save_recommendation(title="Rec B", description="desc", category="ai_assisted", confidence=0.7)
        all_recs = db.get_recommendations()
        assert len(all_recs) == 2
    finally:
        db.close()


def test_update_recommendation_status():
    db = _make_db()
    try:
        rec_id = db.save_recommendation(title="Test", description="d", category="ai_assisted", confidence=0.8)
        db.update_recommendation_status(rec_id, "accepted", "Looks useful")
        recs = db.get_recommendations(status="accepted")
        assert len(recs) == 1
        assert recs[0]["user_response"] == "Looks useful"
    finally:
        db.close()


def test_record_and_get_agent_executions():
    db = _make_db()
    try:
        exec_id = db.record_agent_execution(
            agent_name="pr_writer",
            status="completed",
            output_data="PR description content",
        )
        assert exec_id > 0
        execs = db.get_agent_executions()
        assert len(execs) == 1
        assert execs[0]["agent_name"] == "pr_writer"
        assert execs[0]["status"] == "completed"
    finally:
        db.close()


def test_purge_old_data():
    db = _make_db()
    try:
        db.record_activity(activity_type="coding", source="Code.exe", title="old")
        # With 365-day retention, a just-inserted record should not be deleted
        deleted = db.purge_old_data(retention_days=365)
        assert deleted == 0
        assert db.get_activity_count() == 1
        # With 0-day retention, everything gets purged
        deleted = db.purge_old_data(retention_days=0)
        assert deleted == 1
        assert db.get_activity_count() == 0
    finally:
        db.close()
