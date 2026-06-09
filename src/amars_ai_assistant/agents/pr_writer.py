"""PR description writer agent — generates PR descriptions from git diffs."""

from __future__ import annotations

import logging
import subprocess
from pathlib import Path

from amars_ai_assistant.llm_client import LLMClient

logger = logging.getLogger(__name__)

PR_SYSTEM_PROMPT = """You are a senior developer writing a pull request description.
Write a clear, well-structured PR description in markdown with:
- A concise title line
- A summary of what changed and why
- A bullet list of key changes
- Any notable implementation decisions
- Testing notes if applicable

Keep it professional and informative. Do NOT invent changes — only describe what the diff shows."""


def _get_recent_diff(repo_path: str, base_branch: str = "main") -> str | None:
    """Get the diff of the current branch against the base branch."""
    try:
        # Try to diff against base branch
        result = subprocess.run(
            ["git", "diff", f"{base_branch}...HEAD", "--stat"],
            cwd=repo_path,
            capture_output=True,
            text=True,
            timeout=15,
        )
        if result.returncode != 0:
            # Fall back to last commit diff
            result = subprocess.run(
                ["git", "diff", "HEAD~1", "--stat"],
                cwd=repo_path,
                capture_output=True,
                text=True,
                timeout=15,
            )

        stat = result.stdout.strip() if result.returncode == 0 else ""

        # Get the actual diff (limited to avoid token overflow)
        diff_result = subprocess.run(
            ["git", "diff", "HEAD~1"],
            cwd=repo_path,
            capture_output=True,
            text=True,
            timeout=15,
        )
        diff_text = diff_result.stdout.strip() if diff_result.returncode == 0 else ""

        # Truncate large diffs
        if len(diff_text) > 8000:
            diff_text = diff_text[:8000] + "\n\n... (diff truncated)"

        return f"## Files Changed\n{stat}\n\n## Diff\n{diff_text}" if (stat or diff_text) else None
    except (subprocess.TimeoutExpired, FileNotFoundError):
        logger.error("Failed to get git diff for %s", repo_path, exc_info=True)
        return None


def _get_branch_name(repo_path: str) -> str:
    """Get the current branch name."""
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--abbrev-ref", "HEAD"],
            cwd=repo_path,
            capture_output=True,
            text=True,
            timeout=5,
        )
        return result.stdout.strip() if result.returncode == 0 else "unknown"
    except (subprocess.TimeoutExpired, FileNotFoundError):
        return "unknown"


def _get_commit_messages(repo_path: str, count: int = 5) -> str:
    """Get recent commit messages."""
    try:
        result = subprocess.run(
            ["git", "log", f"-{count}", "--oneline", "--no-decorate"],
            cwd=repo_path,
            capture_output=True,
            text=True,
            timeout=5,
        )
        return result.stdout.strip() if result.returncode == 0 else ""
    except (subprocess.TimeoutExpired, FileNotFoundError):
        return ""


def generate_pr_description(
    repo_path: str,
    llm: LLMClient | None = None,
    base_branch: str = "main",
) -> dict[str, str]:
    """Generate a PR description for the current branch.

    Returns a dict with 'title', 'body', and 'branch' keys.
    """
    if llm is None:
        from amars_ai_assistant.llm_client import get_primary_client
        llm = get_primary_client()

    branch = _get_branch_name(repo_path)
    diff = _get_recent_diff(repo_path, base_branch)
    commits = _get_commit_messages(repo_path)

    if not diff:
        return {
            "title": f"PR: {branch}",
            "body": "No changes detected in diff.",
            "branch": branch,
        }

    prompt = (
        f"Branch: {branch}\n\n"
        f"Recent commits:\n{commits}\n\n"
        f"Changes:\n{diff}\n\n"
        "Write a pull request description for these changes."
    )

    try:
        response = llm.chat(prompt, system=PR_SYSTEM_PROMPT, max_tokens=1500)
        # Split first line as title
        lines = response.strip().split("\n", 1)
        title = lines[0].lstrip("#").strip()
        body = lines[1].strip() if len(lines) > 1 else ""

        return {"title": title, "body": body, "branch": branch}
    except Exception:
        logger.error("LLM call failed for PR description", exc_info=True)
        return {
            "title": f"PR: {branch}",
            "body": f"*Auto-generation failed. Manual description needed.*\n\nCommits:\n{commits}",
            "branch": branch,
        }
