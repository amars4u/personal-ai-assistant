"""Tests for agent templates, factory, and execution pool."""

import tempfile
import time
from pathlib import Path

from amars_ai_assistant.agents.templates import (
    TEMPLATE_REGISTRY,
    ApprovalTier,
    get_template,
    match_template,
)
from amars_ai_assistant.agents.pool import AgentStatus, ExecutionPool
from amars_ai_assistant.storage import ActivityDatabase


def test_template_registry_has_all_templates():
    expected = {
        "pr_description_writer",
        "standup_summary",
        "code_review_first_pass",
        "meeting_notes_processor",
        "weekly_report_generator",
        "documentation_updater",
        "test_generator",
        "morning_briefing",
    }
    assert expected == set(TEMPLATE_REGISTRY.keys())


def test_get_template_returns_correct_template():
    tmpl = get_template("pr_description_writer")
    assert tmpl is not None
    assert tmpl.name == "pr_description_writer"
    assert tmpl.approval_tier == ApprovalTier.APPROVE_ONCE


def test_get_template_returns_none_for_unknown():
    assert get_template("nonexistent") is None


def test_match_template_pr():
    tmpl = match_template("Build a PR writer agent")
    assert tmpl is not None
    assert tmpl.name == "pr_description_writer"


def test_match_template_standup():
    tmpl = match_template("Create a daily standup summary")
    assert tmpl is not None
    assert tmpl.name == "standup_summary"


def test_match_template_code_review():
    tmpl = match_template("Do a first-pass code review on changes")
    assert tmpl is not None
    assert tmpl.name == "code_review_first_pass"


def test_match_template_no_match():
    tmpl = match_template("something completely unrelated xyz")
    assert tmpl is None


def test_execution_pool_submit_and_complete():
    pool = ExecutionPool(max_concurrent=2)

    def fake_agent(input_data):
        return f"result: {input_data.get('value', 'none')}"

    run_id = pool.submit("test_agent", fake_agent, {"value": "hello"})
    assert run_id == 1

    # Wait for completion
    time.sleep(0.5)

    run = pool.get_status(run_id)
    assert run is not None
    assert run.status == AgentStatus.COMPLETED
    assert run.output == "result: hello"


def test_execution_pool_handles_failure():
    pool = ExecutionPool(max_concurrent=2)

    def failing_agent(input_data):
        raise ValueError("something went wrong")

    run_id = pool.submit("bad_agent", failing_agent, {})
    time.sleep(0.5)

    run = pool.get_status(run_id)
    assert run is not None
    assert run.status == AgentStatus.FAILED
    assert "something went wrong" in run.error


def test_execution_pool_history():
    pool = ExecutionPool(max_concurrent=2)

    def ok_agent(data):
        return "ok"

    pool.submit("a1", ok_agent, {})
    pool.submit("a2", ok_agent, {})
    time.sleep(0.5)

    history = pool.get_history()
    assert len(history) == 2
