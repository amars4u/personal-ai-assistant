"""Activity classifier - categorizes activities into work types using LLM."""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)

# Activity categories
CATEGORIES = [
    "coding",
    "code_review",
    "documentation",
    "communication",
    "research",
    "meeting",
    "devops",
    "testing",
    "admin",
    "break",
    "unknown",
]


def classify_from_window(title: str, process_name: str) -> str:
    """Classify activity from window title and process name using heuristics.
    
    Fast, local, zero-cost classification for the common cases.
    Falls back to 'unknown' for ambiguous activities.
    """
    title_lower = title.lower()
    proc_lower = process_name.lower()

    # IDE / Coding
    if proc_lower in ("devenv.exe", "code.exe", "code - insiders.exe", "rider64.exe"):
        if any(kw in title_lower for kw in ("test", ".test.", "tests")):
            return "testing"
        if any(kw in title_lower for kw in ("pull request", "pr #", "review")):
            return "code_review"
        return "coding"

    # Terminals
    if proc_lower in ("windowsterminal.exe", "powershell.exe", "cmd.exe", "wt.exe"):
        if any(kw in title_lower for kw in ("docker", "kubectl", "az ", "pipeline", "deploy")):
            return "devops"
        if any(kw in title_lower for kw in ("test", "pytest", "dotnet test")):
            return "testing"
        return "coding"

    # Browsers
    if proc_lower in ("msedge.exe", "chrome.exe", "firefox.exe", "brave.exe"):
        if any(kw in title_lower for kw in ("pull request", "pr #", "review", "diff")):
            return "code_review"
        if any(kw in title_lower for kw in ("boards", "backlog", "sprint", "jira", "work item")):
            return "admin"
        if any(kw in title_lower for kw in ("docs.", "learn.microsoft", "stackoverflow", "documentation")):
            return "research"
        if any(kw in title_lower for kw in ("teams", "outlook", "mail", "gmail", "slack")):
            return "communication"
        if any(kw in title_lower for kw in ("azure portal", "devops", "pipeline", "ci/cd")):
            return "devops"
        if any(kw in title_lower for kw in ("wiki", "confluence", "notion", "readme")):
            return "documentation"
        return "research"

    # Communication
    if proc_lower in ("teams.exe", "slack.exe", "outlook.exe", "zoom.exe"):
        if any(kw in title_lower for kw in ("meeting", "call", "huddle")):
            return "meeting"
        return "communication"

    # Documentation
    if proc_lower in ("winword.exe", "excel.exe", "powerpnt.exe", "onenote.exe"):
        return "documentation"

    # File Explorer
    if proc_lower in ("explorer.exe",):
        return "admin"

    return "unknown"


def build_activity_text(activity: dict[str, Any]) -> str:
    """Build a text representation of an activity for embedding/LLM analysis."""
    parts = []
    if activity.get("type"):
        parts.append(f"[{activity['type']}]")
    if activity.get("source"):
        parts.append(f"({activity['source']})")
    if activity.get("title"):
        parts.append(activity["title"])
    if activity.get("content"):
        parts.append(f": {activity['content'][:200]}")
    return " ".join(parts)
