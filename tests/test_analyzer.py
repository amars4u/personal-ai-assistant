"""Tests for recommender analyzer."""

from amars_ai_assistant.recommender.analyzer import (
    build_analysis_input,
    generate_weekly_report,
    parse_recommendations,
)


def test_parse_valid_recommendations():
    llm_response = """[
        {
            "title": "Automate PR Descriptions",
            "category": "fully_automatable",
            "confidence": 0.92,
            "evidence": "23 PRs in 30 days",
            "estimated_savings": "4 hours/month",
            "action": "Build a PR writer agent"
        }
    ]"""
    recs = parse_recommendations(llm_response)
    assert len(recs) == 1
    assert recs[0]["title"] == "Automate PR Descriptions"
    assert recs[0]["confidence"] == 0.92


def test_parse_recommendations_with_code_fence():
    llm_response = """```json
    [{"title": "Test", "confidence": 0.5, "category": "ai_assisted"}]
    ```"""
    recs = parse_recommendations(llm_response)
    assert len(recs) == 1


def test_parse_invalid_json():
    recs = parse_recommendations("this is not json")
    assert recs == []


def test_build_analysis_input():
    prompt = build_analysis_input(
        activity_summary={"total": 100, "by_type": {"coding": 60}, "by_source": {"Code.exe": 60}},
        patterns=[{"pattern_type": "test", "description": "test pattern", "confidence": 0.8}],
        recent_activities=[{"timestamp": "2026-05-20T09:00:00", "type": "coding", "source": "Code.exe", "title": "main.py"}],
    )
    assert "100" in prompt
    assert "coding" in prompt


def test_generate_weekly_report():
    report = generate_weekly_report(
        recommendations=[{
            "title": "Test Rec",
            "category": "fully_automatable",
            "confidence": 0.9,
            "evidence": "data",
            "estimated_savings": "2h/month",
            "action": "do it",
        }],
        activity_summary={"total": 50, "by_type": {"coding": 30}, "by_source": {"Code.exe": 30}},
        patterns=[],
    )
    assert "Weekly AI Insights Report" in report
    assert "Test Rec" in report


def test_generate_report_no_recommendations():
    report = generate_weekly_report(
        recommendations=[],
        activity_summary={"total": 10, "by_type": {}, "by_source": {}},
        patterns=[],
    )
    assert "Not enough data" in report


def test_build_analysis_input_with_empty_patterns():
    prompt = build_analysis_input(
        activity_summary={"total": 0, "by_type": {}, "by_source": {}},
        patterns=[],
        recent_activities=[],
    )
    assert "No patterns detected yet" in prompt
