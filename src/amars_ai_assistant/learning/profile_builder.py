"""Work profile builder — analyzes daily/weekly rhythms and productivity patterns."""

from __future__ import annotations

import logging
from collections import Counter, defaultdict
from datetime import datetime
from typing import Any

logger = logging.getLogger(__name__)


def build_daily_profile(activities: list[dict[str, Any]]) -> dict[str, Any]:
    """Build a profile of how a typical day looks based on activity data."""
    hour_categories: dict[int, Counter] = defaultdict(Counter)
    hour_durations: dict[int, int] = defaultdict(int)

    for a in activities:
        try:
            ts = datetime.fromisoformat(a["timestamp"])
            category = a.get("type", "unknown")
            hour_categories[ts.hour][category] += 1
            hour_durations[ts.hour] += 1
        except (KeyError, ValueError):
            continue

    hourly_profile = {}
    for hour in range(24):
        if hour in hour_categories:
            top = hour_categories[hour].most_common(3)
            hourly_profile[hour] = {
                "primary_activity": top[0][0] if top else "unknown",
                "activity_count": hour_durations[hour],
                "breakdown": {cat: count for cat, count in top},
            }

    # Find peak productive hours (top 3 by activity count, excluding breaks/unknown)
    productive_hours = sorted(
        [(h, data["activity_count"]) for h, data in hourly_profile.items()
         if data["primary_activity"] not in ("break", "unknown")],
        key=lambda x: x[1],
        reverse=True,
    )
    peak_hours = [h for h, _ in productive_hours[:3]]

    return {
        "hourly_profile": hourly_profile,
        "peak_hours": sorted(peak_hours),
        "total_active_hours": len(hourly_profile),
    }


def build_weekly_profile(activities: list[dict[str, Any]]) -> dict[str, Any]:
    """Build a weekly rhythm profile — which days are busiest and what happens when."""
    day_names = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    day_categories: dict[int, Counter] = defaultdict(Counter)
    day_counts: dict[int, int] = defaultdict(int)

    for a in activities:
        try:
            ts = datetime.fromisoformat(a["timestamp"])
            weekday = ts.weekday()
            category = a.get("type", "unknown")
            day_categories[weekday][category] += 1
            day_counts[weekday] += 1
        except (KeyError, ValueError):
            continue

    weekly = {}
    for day_num in range(7):
        if day_num in day_categories:
            top = day_categories[day_num].most_common(3)
            weekly[day_names[day_num]] = {
                "total_activities": day_counts[day_num],
                "primary_activity": top[0][0] if top else "unknown",
                "breakdown": {cat: count for cat, count in top},
            }

    busiest = max(day_counts.items(), key=lambda x: x[1], default=(0, 0))

    return {
        "daily_breakdown": weekly,
        "busiest_day": day_names[busiest[0]] if day_counts else "N/A",
    }


def estimate_task_durations(activities: list[dict[str, Any]]) -> dict[str, float]:
    """Estimate average duration per activity category in minutes.

    Uses the gap between consecutive activities as a proxy for duration.
    """
    sorted_acts = sorted(activities, key=lambda a: a.get("timestamp", ""))
    category_durations: dict[str, list[float]] = defaultdict(list)

    for i in range(len(sorted_acts) - 1):
        try:
            ts_current = datetime.fromisoformat(sorted_acts[i]["timestamp"])
            ts_next = datetime.fromisoformat(sorted_acts[i + 1]["timestamp"])
            gap_minutes = (ts_next - ts_current).total_seconds() / 60
            # Cap at 30 minutes — longer gaps likely mean idle/away
            if 0 < gap_minutes <= 30:
                category = sorted_acts[i].get("type", "unknown")
                category_durations[category].append(gap_minutes)
        except (KeyError, ValueError):
            continue

    averages = {}
    for category, durations in category_durations.items():
        if durations:
            averages[category] = round(sum(durations) / len(durations), 1)

    return averages


def detect_focus_sessions(
    activities: list[dict[str, Any]], min_duration_minutes: int = 25,
) -> list[dict[str, Any]]:
    """Detect focus sessions — stretches where the user stays in one category."""
    sorted_acts = sorted(activities, key=lambda a: a.get("timestamp", ""))
    sessions: list[dict[str, Any]] = []

    if not sorted_acts:
        return sessions

    current_category = sorted_acts[0].get("type", "unknown")
    session_start = sorted_acts[0].get("timestamp", "")
    session_count = 1

    for i in range(1, len(sorted_acts)):
        cat = sorted_acts[i].get("type", "unknown")
        try:
            ts = datetime.fromisoformat(sorted_acts[i]["timestamp"])
            ts_prev = datetime.fromisoformat(sorted_acts[i - 1]["timestamp"])
            gap = (ts - ts_prev).total_seconds() / 60
        except (KeyError, ValueError):
            gap = 0

        if cat == current_category and gap <= 10:
            session_count += 1
        else:
            # End current session
            try:
                start_ts = datetime.fromisoformat(session_start)
                end_ts = datetime.fromisoformat(sorted_acts[i - 1]["timestamp"])
                duration = (end_ts - start_ts).total_seconds() / 60
                if duration >= min_duration_minutes:
                    sessions.append({
                        "category": current_category,
                        "start": session_start,
                        "end": sorted_acts[i - 1]["timestamp"],
                        "duration_minutes": round(duration, 1),
                        "activity_count": session_count,
                    })
            except (KeyError, ValueError):
                pass

            current_category = cat
            session_start = sorted_acts[i].get("timestamp", "")
            session_count = 1

    # Close the final session
    try:
        start_ts = datetime.fromisoformat(session_start)
        end_ts = datetime.fromisoformat(sorted_acts[-1]["timestamp"])
        duration = (end_ts - start_ts).total_seconds() / 60
        if duration >= min_duration_minutes:
            sessions.append({
                "category": current_category,
                "start": session_start,
                "end": sorted_acts[-1]["timestamp"],
                "duration_minutes": round(duration, 1),
                "activity_count": session_count,
            })
    except (KeyError, ValueError):
        pass

    return sessions


def build_full_profile(activities: list[dict[str, Any]]) -> dict[str, Any]:
    """Build a comprehensive work profile from activity data."""
    return {
        "daily": build_daily_profile(activities),
        "weekly": build_weekly_profile(activities),
        "task_durations": estimate_task_durations(activities),
        "focus_sessions": detect_focus_sessions(activities),
        "total_activities": len(activities),
    }
