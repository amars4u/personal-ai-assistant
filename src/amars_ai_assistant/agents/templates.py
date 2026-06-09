"""Agent template definitions — blueprints for dynamically created agents."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import IntEnum
from typing import Any


class ApprovalTier(IntEnum):
    """Approval tiers for agent execution."""
    AUTO = 1       # Low-risk, auto-execute
    APPROVE_ONCE = 2  # Ask once, then auto for future runs
    ALWAYS_ASK = 3    # Always require human approval


@dataclass
class AgentTemplate:
    """Blueprint for an agent that can be instantiated by the factory."""
    name: str
    description: str
    role: str
    goal: str
    approval_tier: ApprovalTier = ApprovalTier.APPROVE_ONCE
    schedule: str | None = None  # cron-like or "on_event"
    trigger_event: str | None = None  # e.g. "git_commit", "file_change"
    max_iterations: int = 5
    required_tools: list[str] = field(default_factory=list)
    output_type: str = "text"  # text, json, markdown, file


# ── Built-in templates ───────────────────────────────────────────────────────

PR_WRITER = AgentTemplate(
    name="pr_description_writer",
    description="Generates PR descriptions from git diffs",
    role="Technical Writer",
    goal="Write clear, comprehensive pull request descriptions from code changes",
    approval_tier=ApprovalTier.APPROVE_ONCE,
    trigger_event="git_commit",
    required_tools=["git"],
    output_type="markdown",
)

STANDUP_SUMMARY = AgentTemplate(
    name="standup_summary",
    description="Generates daily standup summaries from yesterday's activities",
    role="Scrum Assistant",
    goal="Create a concise standup summary: what was done, what's planned, any blockers",
    approval_tier=ApprovalTier.AUTO,
    schedule="daily_morning",
    output_type="markdown",
)

CODE_REVIEW_FIRST_PASS = AgentTemplate(
    name="code_review_first_pass",
    description="Performs an initial code review pass on recent changes",
    role="Code Reviewer",
    goal="Review code changes for bugs, style issues, and improvement opportunities",
    approval_tier=ApprovalTier.APPROVE_ONCE,
    trigger_event="git_commit",
    required_tools=["git"],
    output_type="markdown",
)

MEETING_NOTES = AgentTemplate(
    name="meeting_notes_processor",
    description="Processes and summarizes meeting notes",
    role="Note Taker",
    goal="Extract action items, decisions, and key points from meeting notes",
    approval_tier=ApprovalTier.AUTO,
    output_type="markdown",
)

WEEKLY_REPORT = AgentTemplate(
    name="weekly_report_generator",
    description="Generates weekly productivity and insights reports",
    role="Report Analyst",
    goal="Analyze the week's activities and produce an insightful weekly report",
    approval_tier=ApprovalTier.AUTO,
    schedule="weekly_friday",
    output_type="markdown",
)

DOCUMENTATION_UPDATER = AgentTemplate(
    name="documentation_updater",
    description="Identifies stale documentation and suggests updates",
    role="Documentation Specialist",
    goal="Find documentation that needs updating based on code changes",
    approval_tier=ApprovalTier.APPROVE_ONCE,
    required_tools=["git"],
    output_type="markdown",
)

TEST_GENERATOR = AgentTemplate(
    name="test_generator",
    description="Generates test cases for new or modified code",
    role="Test Engineer",
    goal="Create comprehensive test cases covering edge cases and common scenarios",
    approval_tier=ApprovalTier.ALWAYS_ASK,
    trigger_event="file_change",
    required_tools=["git"],
    output_type="text",
)

MORNING_BRIEFING = AgentTemplate(
    name="morning_briefing",
    description="Creates a morning briefing with pending items and priorities",
    role="Personal Assistant",
    goal="Compile a morning briefing with yesterday's unfinished items, today's priorities, and key metrics",
    approval_tier=ApprovalTier.AUTO,
    schedule="daily_morning",
    output_type="markdown",
)


# Registry of all built-in templates
TEMPLATE_REGISTRY: dict[str, AgentTemplate] = {
    t.name: t for t in [
        PR_WRITER,
        STANDUP_SUMMARY,
        CODE_REVIEW_FIRST_PASS,
        MEETING_NOTES,
        WEEKLY_REPORT,
        DOCUMENTATION_UPDATER,
        TEST_GENERATOR,
        MORNING_BRIEFING,
    ]
}


def get_template(name: str) -> AgentTemplate | None:
    """Look up a template by name."""
    return TEMPLATE_REGISTRY.get(name)


def match_template(recommendation_action: str) -> AgentTemplate | None:
    """Try to match a recommendation action string to a template."""
    action_lower = recommendation_action.lower()
    keywords_map: dict[str, str] = {
        "pr": "pr_description_writer",
        "pull request": "pr_description_writer",
        "standup": "standup_summary",
        "daily summary": "standup_summary",
        "code review": "code_review_first_pass",
        "review": "code_review_first_pass",
        "meeting": "meeting_notes_processor",
        "weekly report": "weekly_report_generator",
        "weekly insight": "weekly_report_generator",
        "documentation": "documentation_updater",
        "docs": "documentation_updater",
        "test": "test_generator",
        "morning": "morning_briefing",
        "briefing": "morning_briefing",
    }
    for keyword, template_name in keywords_map.items():
        if keyword in action_lower:
            return TEMPLATE_REGISTRY.get(template_name)
    return None
