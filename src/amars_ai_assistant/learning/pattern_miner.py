"""Pattern miner - detects repetitive workflows from activity sequences."""

from __future__ import annotations

import logging
from collections import Counter
from datetime import datetime, timedelta
from typing import Any

logger = logging.getLogger(__name__)


def detect_app_switching_patterns(
    activities: list[dict[str, Any]], min_frequency: int = 3
) -> list[dict[str, Any]]:
    """Detect frequent app-switching sequences (bigrams and trigrams).
    
    Example output: "VS Code → Chrome (ADO) → VS Code" happens 12 times/day
    """
    if len(activities) < 3:
        return []

    # Build sequence of (source, category) pairs
    sequence = [(a.get("source", ""), a.get("type", "")) for a in activities]

    # Bigrams
    bigrams = Counter()
    for i in range(len(sequence) - 1):
        bigrams[(sequence[i], sequence[i + 1])] += 1

    # Trigrams
    trigrams = Counter()
    for i in range(len(sequence) - 2):
        trigrams[(sequence[i], sequence[i + 1], sequence[i + 2])] += 1

    patterns = []
    for trigram, count in trigrams.most_common(20):
        if count >= min_frequency:
            labels = [f"{s[0]}({s[1]})" for s in trigram]
            patterns.append({
                "pattern_type": "app_switch_sequence",
                "description": " → ".join(labels),
                "frequency": count,
                "confidence": min(count / 10, 1.0),
            })

    return patterns


def detect_time_patterns(
    activities: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Detect time-of-day patterns (what you do at what time)."""
    if not activities:
        return []

    hour_categories: dict[int, Counter] = {}
    for a in activities:
        try:
            ts = datetime.fromisoformat(a["timestamp"])
            hour = ts.hour
            category = a.get("type", "unknown")
            if hour not in hour_categories:
                hour_categories[hour] = Counter()
            hour_categories[hour][category] += 1
        except (KeyError, ValueError):
            continue

    patterns = []
    for hour in sorted(hour_categories):
        top = hour_categories[hour].most_common(1)
        if top:
            category, count = top[0]
            if count >= 5:
                patterns.append({
                    "pattern_type": "time_of_day",
                    "description": f"Hour {hour:02d}:00 - primarily {category} ({count} occurrences)",
                    "frequency": count,
                    "confidence": min(count / 20, 1.0),
                    "details": {"hour": hour, "category": category},
                })

    return patterns


def detect_repetitive_tasks(
    activities: list[dict[str, Any]], min_occurrences: int = 5
) -> list[dict[str, Any]]:
    """Detect tasks that happen repeatedly with similar titles."""
    title_counter: Counter = Counter()
    for a in activities:
        title = a.get("title", "")
        if title and title != "[REDACTED - sensitive content]":
            # Normalize: strip numbers, hashes to find similar titles
            normalized = title.strip()
            if len(normalized) > 10:
                title_counter[normalized] += 1

    patterns = []
    for title, count in title_counter.most_common(20):
        if count >= min_occurrences:
            patterns.append({
                "pattern_type": "repetitive_task",
                "description": f'"{title[:80]}" occurred {count} times',
                "frequency": count,
                "confidence": min(count / 10, 1.0),
            })

    return patterns


def detect_context_switching(
    activities: list[dict[str, Any]], window_minutes: int = 30
) -> list[dict[str, Any]]:
    """Detect high context-switching periods."""
    if len(activities) < 5:
        return []

    # Group activities into time windows
    windows: dict[str, set] = {}
    for a in activities:
        try:
            ts = datetime.fromisoformat(a["timestamp"])
            window_key = ts.strftime(f"%Y-%m-%d %H:") + str((ts.minute // window_minutes) * window_minutes).zfill(2)
            if window_key not in windows:
                windows[window_key] = set()
            windows[window_key].add(a.get("source", "unknown"))
        except (KeyError, ValueError):
            continue

    # Windows with many different apps = high context switching
    patterns = []
    high_switch_windows = [(k, len(v)) for k, v in windows.items() if len(v) >= 5]
    if high_switch_windows:
        avg_switches = sum(s for _, s in high_switch_windows) / len(high_switch_windows)
        patterns.append({
            "pattern_type": "context_switching",
            "description": (
                f"{len(high_switch_windows)} high-context-switch periods detected "
                f"(avg {avg_switches:.1f} apps per {window_minutes}min window)"
            ),
            "frequency": len(high_switch_windows),
            "confidence": min(len(high_switch_windows) / 10, 1.0),
        })

    return patterns


def run_pattern_detection(activities: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Run all pattern detectors and return combined results."""
    all_patterns = []
    all_patterns.extend(detect_app_switching_patterns(activities))
    all_patterns.extend(detect_time_patterns(activities))
    all_patterns.extend(detect_repetitive_tasks(activities))
    all_patterns.extend(detect_context_switching(activities))

    # Sort by confidence descending
    all_patterns.sort(key=lambda p: p.get("confidence", 0), reverse=True)
    return all_patterns
