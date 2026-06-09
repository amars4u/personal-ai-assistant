"""Agent factory, execution pool, and templates for dynamic agent creation."""

from amars_ai_assistant.agents.factory import AgentFactory
from amars_ai_assistant.agents.pool import ExecutionPool
from amars_ai_assistant.agents.templates import TEMPLATE_REGISTRY, AgentTemplate, get_template, match_template

__all__ = [
    "AgentFactory",
    "ExecutionPool",
    "TEMPLATE_REGISTRY",
    "AgentTemplate",
    "get_template",
    "match_template",
]
