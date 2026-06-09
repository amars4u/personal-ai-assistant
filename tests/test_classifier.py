"""Tests for activity classifier."""

from amars_ai_assistant.learning.classifier import classify_from_window


def test_classify_vscode_as_coding():
    assert classify_from_window("main.py - MyProject", "Code - Insiders.exe") == "coding"


def test_classify_vscode_tests_as_testing():
    assert classify_from_window("test_main.py - MyProject", "Code - Insiders.exe") == "testing"


def test_classify_browser_stackoverflow_as_research():
    assert classify_from_window("python list comprehension - Stack Overflow", "msedge.exe") == "research"


def test_classify_browser_pr_as_code_review():
    assert classify_from_window("Pull Request #1234 - Azure DevOps", "msedge.exe") == "code_review"


def test_classify_teams_meeting():
    assert classify_from_window("Sprint Planning Meeting | Microsoft Teams", "Teams.exe") == "meeting"


def test_classify_teams_chat_as_communication():
    assert classify_from_window("Chat with John", "Teams.exe") == "communication"


def test_classify_outlook_as_communication():
    assert classify_from_window("Inbox - Outlook", "outlook.exe") == "communication"


def test_classify_terminal_as_coding():
    assert classify_from_window("PowerShell", "WindowsTerminal.exe") == "coding"


def test_classify_terminal_docker_as_devops():
    assert classify_from_window("docker compose up", "WindowsTerminal.exe") == "devops"


def test_classify_browser_ado_boards_as_admin():
    assert classify_from_window("Boards - Sprint 15 Backlog", "msedge.exe") == "admin"


def test_classify_unknown_app():
    assert classify_from_window("Some Random App", "randomapp.exe") == "unknown"


def test_classify_word_as_documentation():
    assert classify_from_window("Project Plan.docx", "WINWORD.EXE") == "documentation"
