"""Tests for work profile builder."""

from amars_ai_assistant.learning.profile_builder import (
    build_daily_profile,
    build_full_profile,
    build_weekly_profile,
    detect_focus_sessions,
    estimate_task_durations,
)


def _make_activities(data: list[tuple[str, str, str, str]]) -> list[dict]:
    return [
        {"timestamp": ts, "type": t, "source": s, "title": title}
        for ts, t, s, title in data
    ]


def test_build_daily_profile():
    activities = _make_activities([
        (f"2026-05-20T09:{i:02d}:00", "coding", "Code.exe", f"file{i}.py")
        for i in range(20)
    ] + [
        (f"2026-05-20T14:{i:02d}:00", "meeting", "Teams.exe", f"call{i}")
        for i in range(10)
    ])
    profile = build_daily_profile(activities)
    assert 9 in profile["hourly_profile"]
    assert profile["hourly_profile"][9]["primary_activity"] == "coding"
    assert 14 in profile["hourly_profile"]
    assert profile["hourly_profile"][14]["primary_activity"] == "meeting"
    assert len(profile["peak_hours"]) > 0


def test_build_weekly_profile():
    # Monday = 2026-05-18, Tuesday = 2026-05-19, etc.
    activities = _make_activities([
        (f"2026-05-18T09:{i:02d}:00", "coding", "Code.exe", f"file{i}.py")
        for i in range(15)
    ] + [
        (f"2026-05-19T10:{i:02d}:00", "meeting", "Teams.exe", f"call{i}")
        for i in range(5)
    ])
    profile = build_weekly_profile(activities)
    assert "Monday" in profile["daily_breakdown"]
    assert profile["daily_breakdown"]["Monday"]["primary_activity"] == "coding"
    assert profile["busiest_day"] == "Monday"


def test_estimate_task_durations():
    activities = _make_activities([
        ("2026-05-20T09:00:00", "coding", "Code.exe", "a.py"),
        ("2026-05-20T09:05:00", "coding", "Code.exe", "b.py"),
        ("2026-05-20T09:10:00", "coding", "Code.exe", "c.py"),
        ("2026-05-20T09:15:00", "research", "msedge.exe", "docs"),
        ("2026-05-20T09:25:00", "coding", "Code.exe", "d.py"),
    ])
    durations = estimate_task_durations(activities)
    assert "coding" in durations
    assert durations["coding"] > 0


def test_detect_focus_sessions():
    # 30 minutes of continuous coding
    activities = _make_activities([
        (f"2026-05-20T09:{i:02d}:00", "coding", "Code.exe", f"file{i}.py")
        for i in range(30)
    ])
    sessions = detect_focus_sessions(activities, min_duration_minutes=20)
    assert len(sessions) >= 1
    assert sessions[0]["category"] == "coding"
    assert sessions[0]["duration_minutes"] >= 20


def test_build_full_profile():
    activities = _make_activities([
        (f"2026-05-20T09:{i:02d}:00", "coding", "Code.exe", f"file{i}.py")
        for i in range(20)
    ])
    profile = build_full_profile(activities)
    assert "daily" in profile
    assert "weekly" in profile
    assert "task_durations" in profile
    assert "focus_sessions" in profile
    assert profile["total_activities"] == 20


def test_empty_activities():
    assert build_daily_profile([]) == {"hourly_profile": {}, "peak_hours": [], "total_active_hours": 0}
    assert estimate_task_durations([]) == {}
    assert detect_focus_sessions([]) == []
