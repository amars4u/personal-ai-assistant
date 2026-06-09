"""Analyzer - uses LLM to generate automation recommendations from patterns."""

from __future__ import annotations

import json
import logging
from datetime import datetime
from typing import Any

logger = logging.getLogger(__name__)

ANALYSIS_PROMPT = """You are a Personal AI Work Assistant analyzing a developer's work patterns.

Based on the activity data and detected patterns below, identify tasks that could be automated or assisted by AI.

## Activity Summary (Last {period})
{activity_summary}

## Detected Patterns
{patterns}

## Recent Activities Sample
{recent_activities}

---

For each recommendation, provide:
1. A clear title
2. Which category it falls into: "fully_automatable", "ai_assisted", or "needs_human_judgment"
3. A confidence score (0.0 to 1.0) based on how strong the evidence is
4. What evidence from the data supports this recommendation
5. Estimated time savings per month
6. A concrete action to implement it

Return your response as a JSON array of objects with these fields:
- title (string)
- category (string: fully_automatable | ai_assisted | needs_human_judgment)
- confidence (float: 0.0-1.0)
- evidence (string)
- estimated_savings (string, e.g. "3 hours/month")
- action (string: what to build/do)

Return ONLY the JSON array, no other text.
"""


def build_analysis_input(
    activity_summary: dict[str, Any],
    patterns: list[dict[str, Any]],
    recent_activities: list[dict[str, Any]],
    period: str = "7 days",
) -> str:
    """Build the prompt for LLM analysis."""
    # Format activity summary
    summary_lines = [f"- Total activities: {activity_summary.get('total', 0)}"]
    for category, count in activity_summary.get("by_type", {}).items():
        summary_lines.append(f"- {category}: {count} activities")
    for source, count in list(activity_summary.get("by_source", {}).items())[:10]:
        summary_lines.append(f"- App: {source}: {count} activities")

    # Format patterns
    pattern_lines = []
    for p in patterns[:15]:
        pattern_lines.append(
            f"- [{p['pattern_type']}] {p['description']} (confidence: {p.get('confidence', 0):.2f})"
        )

    # Format recent activities (sample)
    activity_lines = []
    for a in recent_activities[:30]:
        ts = a.get("timestamp", "")[:19]
        activity_lines.append(
            f"  {ts} | {a.get('type', '?'):15s} | {a.get('source', '?'):25s} | {a.get('title', '')[:60]}"
        )

    return ANALYSIS_PROMPT.format(
        period=period,
        activity_summary="\n".join(summary_lines),
        patterns="\n".join(pattern_lines) if pattern_lines else "No patterns detected yet.",
        recent_activities="\n".join(activity_lines) if activity_lines else "No recent activities.",
    )


def parse_recommendations(llm_response: str) -> list[dict[str, Any]]:
    """Parse the LLM response into structured recommendations."""
    # Strip markdown code fences if present
    text = llm_response.strip()
    if text.startswith("```"):
        lines = text.split("\n")
        text = "\n".join(lines[1:])
        if text.endswith("```"):
            text = text[:-3]
        text = text.strip()

    try:
        recs = json.loads(text)
        if isinstance(recs, list):
            valid = []
            for r in recs:
                if isinstance(r, dict) and "title" in r and "confidence" in r:
                    valid.append({
                        "title": str(r["title"]),
                        "category": str(r.get("category", "ai_assisted")),
                        "confidence": float(r.get("confidence", 0.5)),
                        "evidence": str(r.get("evidence", "")),
                        "estimated_savings": str(r.get("estimated_savings", "unknown")),
                        "action": str(r.get("action", "")),
                    })
            return valid
    except (json.JSONDecodeError, ValueError) as e:
        logger.error("Failed to parse LLM recommendations: %s", e)

    return []


def analyze_with_llm(
    activity_summary: dict[str, Any],
    patterns: list[dict[str, Any]],
    recent_activities: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Run full LLM analysis and return parsed recommendations.

    Falls back to an empty list if LLM is unavailable.
    """
    from amars_ai_assistant.llm_client import get_primary_client

    prompt = build_analysis_input(activity_summary, patterns, recent_activities)
    try:
        llm = get_primary_client()
        response = llm.chat(prompt, temperature=0.3, max_tokens=2000)
        recs = parse_recommendations(response)
        logger.info("LLM generated %d recommendations", len(recs))
        return recs
    except Exception:
        logger.warning("LLM analysis failed — returning empty recommendations", exc_info=True)
        return []


def generate_weekly_report(
    recommendations: list[dict[str, Any]],
    activity_summary: dict[str, Any],
    patterns: list[dict[str, Any]],
    week_start: datetime | None = None,
) -> str:
    """Generate a markdown weekly insights report."""
    if week_start is None:
        week_start = datetime.now()

    lines = [
        f"# Weekly AI Insights Report",
        f"**Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M')}",
        f"**Period:** Week of {week_start.strftime('%Y-%m-%d')}",
        "",
        "---",
        "",
        "## Activity Summary",
        "",
        f"- **Total activities tracked:** {activity_summary.get('total', 0)}",
    ]

    for category, count in sorted(
        activity_summary.get("by_type", {}).items(), key=lambda x: x[1], reverse=True
    ):
        pct = (count / max(activity_summary.get("total", 1), 1)) * 100
        lines.append(f"- {category}: {count} ({pct:.0f}%)")

    lines.extend(["", "## Top Apps Used", ""])
    for app, count in list(
        sorted(activity_summary.get("by_source", {}).items(), key=lambda x: x[1], reverse=True)
    )[:10]:
        lines.append(f"- {app}: {count} activities")

    if patterns:
        lines.extend(["", "## Detected Patterns", ""])
        for p in patterns[:10]:
            lines.append(f"- **{p['pattern_type']}:** {p['description']}")

    if recommendations:
        lines.extend(["", "## AI Automation Recommendations", ""])
        for i, rec in enumerate(recommendations, 1):
            emoji = {"fully_automatable": "🤖", "ai_assisted": "🤝", "needs_human_judgment": "👤"}.get(
                rec.get("category", ""), "❓"
            )
            lines.extend([
                f"### {i}. {emoji} {rec['title']}",
                "",
                f"- **Category:** {rec.get('category', 'unknown')}",
                f"- **Confidence:** {rec.get('confidence', 0):.0%}",
                f"- **Estimated savings:** {rec.get('estimated_savings', 'unknown')}",
                f"- **Evidence:** {rec.get('evidence', 'N/A')}",
                f"- **Action:** {rec.get('action', 'N/A')}",
                "",
            ])

        # Total savings estimate
        lines.extend(["---", "", "## Potential Total Savings", ""])
        lines.append("If all recommendations are implemented:")
        for rec in recommendations:
            lines.append(f"- {rec['title']}: **{rec.get('estimated_savings', '?')}**")
    else:
        lines.extend(["", "*Not enough data yet for recommendations. Keep the assistant running!*"])

    return "\n".join(lines)
