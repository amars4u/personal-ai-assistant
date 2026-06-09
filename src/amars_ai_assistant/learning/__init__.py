"""Learning engine - pattern recognition and activity classification."""

from amars_ai_assistant.learning.classifier import classify_from_window
from amars_ai_assistant.learning.pattern_miner import run_pattern_detection
from amars_ai_assistant.learning.profile_builder import build_full_profile

__all__ = [
    "classify_from_window",
    "run_pattern_detection",
    "build_full_profile",
]
