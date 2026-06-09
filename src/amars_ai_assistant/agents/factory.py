"""Agent factory — creates and configures agents from templates and recommendations."""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from amars_ai_assistant.agents.pool import AgentRun, ExecutionPool
from amars_ai_assistant.agents.pr_writer import generate_pr_description
from amars_ai_assistant.agents.templates import (
    TEMPLATE_REGISTRY,
    AgentTemplate,
    ApprovalTier,
    get_template,
    match_template,
)
from amars_ai_assistant.llm_client import LLMClient, get_primary_client
from amars_ai_assistant.storage import ActivityDatabase

logger = logging.getLogger(__name__)


class AgentFactory:
    """Creates and manages agents from templates or recommendations."""

    def __init__(
        self,
        db: ActivityDatabase,
        llm: LLMClient | None = None,
        max_concurrent: int = 3,
    ) -> None:
        self.db = db
        self.llm = llm
        self.pool = ExecutionPool(
            max_concurrent=max_concurrent,
            on_complete=self._on_agent_complete,
        )
        # Track which recommendations have been auto-approved
        self._approved_once: set[str] = set()

    def _get_llm(self) -> LLMClient:
        if self.llm is None:
            self.llm = get_primary_client()
        return self.llm

    def _on_agent_complete(self, run: AgentRun) -> None:
        """Callback when an agent finishes execution."""
        self.db.record_agent_execution(
            agent_name=run.agent_name,
            status=run.status.value,
            input_data=str(run.input_data)[:500],
            output_data=run.output[:2000] if run.output else None,
            error=run.error,
            recommendation_id=run.recommendation_id,
        )
        logger.info(
            "Agent '%s' (run #%d) completed with status: %s",
            run.agent_name, run.id, run.status.value,
        )

    def check_approval(self, template: AgentTemplate) -> bool:
        """Check if an agent execution is approved based on its tier.

        Tier 1 (AUTO): always approved
        Tier 2 (APPROVE_ONCE): approved if previously approved, otherwise needs user input
        Tier 3 (ALWAYS_ASK): always needs user input
        """
        if template.approval_tier == ApprovalTier.AUTO:
            return True
        if template.approval_tier == ApprovalTier.APPROVE_ONCE:
            return template.name in self._approved_once
        return False

    def approve(self, template_name: str) -> None:
        """Mark a template as approved (for Tier 2 agents)."""
        self._approved_once.add(template_name)

    def run_agent(
        self,
        template_name: str,
        input_data: dict[str, Any] | None = None,
        recommendation_id: int | None = None,
    ) -> int | None:
        """Create and run an agent from a template name.

        Returns the run ID, or None if the template doesn't exist.
        """
        template = get_template(template_name)
        if template is None:
            logger.warning("Unknown agent template: %s", template_name)
            return None

        data = input_data or {}
        execute_fn = self._build_execute_fn(template)

        run_id = self.pool.submit(
            agent_name=template.name,
            execute_fn=execute_fn,
            input_data=data,
            recommendation_id=recommendation_id,
        )
        return run_id

    def run_from_recommendation(self, recommendation: dict[str, Any]) -> int | None:
        """Try to match a recommendation to a template and run it."""
        action = recommendation.get("action", "")
        template = match_template(action)
        if template is None:
            logger.info("No matching template for recommendation: %s", recommendation.get("title"))
            return None

        return self.run_agent(
            template.name,
            input_data={"recommendation": recommendation},
            recommendation_id=recommendation.get("id"),
        )

    def _build_execute_fn(self, template: AgentTemplate):
        """Build the execution function for a given template."""
        llm = self._get_llm()

        def _execute(input_data: dict[str, Any]) -> str:
            if template.name == "pr_description_writer":
                return self._run_pr_writer(input_data, llm)
            elif template.name == "standup_summary":
                return self._run_standup_summary(input_data, llm)
            elif template.name == "morning_briefing":
                return self._run_morning_briefing(input_data, llm)
            elif template.name == "weekly_report_generator":
                return self._run_weekly_report(input_data, llm)
            else:
                return self._run_generic_agent(template, input_data, llm)

        return _execute

    def _run_pr_writer(self, input_data: dict[str, Any], llm: LLMClient) -> str:
        repo_path = input_data.get("repo_path", ".")
        base_branch = input_data.get("base_branch", "main")
        result = generate_pr_description(repo_path, llm=llm, base_branch=base_branch)
        return f"# {result['title']}\n\n{result['body']}"

    def _run_standup_summary(self, input_data: dict[str, Any], llm: LLMClient) -> str:
        from datetime import timedelta
        since = datetime.now() - timedelta(days=1)
        activities = self.db.get_activities(since=since, limit=200)
        summary = self.db.get_activity_summary(since=since)

        if summary["total"] < 3:
            return "Not enough activity data for a standup summary."

        activity_text = "\n".join(
            f"- [{a.get('type')}] {a.get('title', 'N/A')}" for a in activities[:50]
        )

        prompt = (
            f"Based on these activities from the last 24 hours, write a brief standup summary.\n\n"
            f"Activities ({summary['total']} total):\n{activity_text}\n\n"
            f"Format:\n**Yesterday:** (what was done)\n**Today:** (what's planned based on patterns)\n**Blockers:** (any detected issues)"
        )

        return llm.chat(prompt, system="You are a scrum assistant creating standup summaries. Be concise.")

    def _run_morning_briefing(self, input_data: dict[str, Any], llm: LLMClient) -> str:
        from datetime import timedelta
        yesterday = datetime.now() - timedelta(days=1)
        activities = self.db.get_activities(since=yesterday, limit=100)
        summary = self.db.get_activity_summary(since=yesterday)

        prompt = (
            f"Create a morning briefing based on yesterday's activity:\n\n"
            f"Total activities: {summary['total']}\n"
            f"By category: {summary['by_type']}\n"
            f"By app: {dict(list(summary['by_source'].items())[:10])}\n\n"
            "Include: key highlights, pending items, suggested priorities for today."
        )

        return llm.chat(prompt, system="You are a personal assistant creating a concise morning briefing.")

    def _run_weekly_report(self, input_data: dict[str, Any], llm: LLMClient) -> str:
        from datetime import timedelta
        from amars_ai_assistant.learning.pattern_miner import run_pattern_detection
        from amars_ai_assistant.recommender.analyzer import generate_weekly_report

        since = datetime.now() - timedelta(days=7)
        activities = self.db.get_activities(since=since, limit=5000)
        summary = self.db.get_activity_summary(since=since)
        patterns = run_pattern_detection(activities)

        # Generate LLM recommendations
        recs = self._generate_llm_recommendations(summary, patterns, activities, llm)

        return generate_weekly_report(
            recommendations=recs,
            activity_summary=summary,
            patterns=patterns,
        )

    def _generate_llm_recommendations(
        self,
        summary: dict,
        patterns: list,
        activities: list,
        llm: LLMClient,
    ) -> list[dict[str, Any]]:
        from amars_ai_assistant.recommender.analyzer import build_analysis_input, parse_recommendations
        prompt = build_analysis_input(summary, patterns, activities[:30])
        try:
            response = llm.chat(prompt, temperature=0.3, max_tokens=2000)
            return parse_recommendations(response)
        except Exception:
            logger.error("Failed to generate LLM recommendations", exc_info=True)
            return []

    def _run_generic_agent(self, template: AgentTemplate, input_data: dict[str, Any], llm: LLMClient) -> str:
        prompt = (
            f"You are a {template.role}.\n"
            f"Your goal: {template.goal}\n\n"
            f"Context:\n{input_data}\n\n"
            "Provide your output now."
        )
        return llm.chat(prompt, temperature=0.3, max_tokens=2000)

    def list_templates(self) -> list[dict[str, Any]]:
        """List all available agent templates."""
        return [
            {
                "name": t.name,
                "description": t.description,
                "approval_tier": t.approval_tier.value,
                "schedule": t.schedule,
                "trigger": t.trigger_event,
            }
            for t in TEMPLATE_REGISTRY.values()
        ]
