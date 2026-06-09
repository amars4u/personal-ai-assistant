"""Tests for pattern miner."""

from amars_ai_assistant.learning.pattern_miner import (
    detect_app_switching_patterns,
    detect_repetitive_tasks,
    detect_time_patterns,
    run_pattern_detection,
)


def _make_activities(data: list[tuple[str, str, str, str]]) -> list[dict]:
    """Helper: create activity dicts from (timestamp, type, source, title) tuples."""
    return [
        {"timestamp": ts, "type": t, "source": s, "title": title}
        for ts, t, s, title in data
    ]


def test_detect_repetitive_tasks():
    activities = _make_activities([
        ("2026-05-20T09:00:00", "coding", "Code.exe", "main.py - WIC360"),
        ("2026-05-20T09:05:00", "coding", "Code.exe", "main.py - WIC360"),
        ("2026-05-20T09:10:00", "coding", "Code.exe", "main.py - WIC360"),
        ("2026-05-20T09:15:00", "coding", "Code.exe", "main.py - WIC360"),
        ("2026-05-20T09:20:00", "coding", "Code.exe", "main.py - WIC360"),
    ])
    patterns = detect_repetitive_tasks(activities, min_occurrences=3)
    assert len(patterns) >= 1
    assert patterns[0]["pattern_type"] == "repetitive_task"


def test_detect_time_patterns():
    activities = _make_activities([
        (f"2026-05-{20+i}T09:0{j}:00", "coding", "Code.exe", f"file{j}.py")
        for i in range(3)
        for j in range(5)
    ])
    patterns = detect_time_patterns(activities)
    # Should detect hour 9 as primarily coding
    hour_9 = [p for p in patterns if p.get("details", {}).get("hour") == 9]
    assert len(hour_9) >= 1


def test_run_all_pattern_detection():
    activities = _make_activities([
        (f"2026-05-20T09:{i:02d}:00", "coding", "Code.exe", f"file{i}.py")
        for i in range(20)
    ])
    patterns = run_pattern_detection(activities)
    assert isinstance(patterns, list)


def test_empty_activities():
    assert detect_app_switching_patterns([]) == []
    assert detect_repetitive_tasks([]) == []
    assert detect_time_patterns([]) == []
