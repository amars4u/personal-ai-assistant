"""Configuration loader for Amars AI Assistant."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field, field_validator


class ObserverConfig(BaseModel):
    enabled: bool = True
    poll_interval_seconds: int = 5
    file_watch_directories: list[str] = Field(default_factory=list)
    git_watch_directories: list[str] = Field(default_factory=list)
    clipboard_monitoring: bool = False
    blocked_apps: list[str] = Field(default_factory=list)
    redact_patterns: list[str] = Field(default_factory=lambda: ["password", "secret", "token", "credential"])

    @field_validator("poll_interval_seconds")
    @classmethod
    def validate_poll_interval(cls, v: int) -> int:
        if v < 1:
            raise ValueError("poll_interval_seconds must be at least 1")
        return v


class StorageConfig(BaseModel):
    database_path: str = "data/activities.db"
    vector_db_path: str = "data/chromadb"
    retention_days: int = 90

    @field_validator("database_path", "vector_db_path")
    @classmethod
    def validate_no_path_traversal(cls, v: str) -> str:
        normalised = os.path.normpath(v)
        if normalised.startswith("..") or os.path.isabs(normalised):
            raise ValueError(f"Path must be relative and within the project directory: {v}")
        return v

    @field_validator("retention_days")
    @classmethod
    def validate_retention(cls, v: int) -> int:
        if v < 1:
            raise ValueError("retention_days must be at least 1")
        return v


class LLMProviderConfig(BaseModel):
    provider: str = "ollama"
    model: str = "llama3.1:8b"
    api_key_env: str = ""
    endpoint_env: str = ""
    base_url: str = ""


class LLMConfig(BaseModel):
    primary: LLMProviderConfig = Field(default_factory=LLMProviderConfig)
    local: LLMProviderConfig = Field(default_factory=lambda: LLMProviderConfig(
        provider="ollama", model="llama3.1:8b", base_url="http://localhost:11434"
    ))
    embeddings: LLMProviderConfig = Field(default_factory=lambda: LLMProviderConfig(
        provider="ollama", model="nomic-embed-text"
    ))


class LearningConfig(BaseModel):
    min_activities_for_analysis: int = 50
    analysis_schedule: str = "weekly"
    analysis_day: str = "friday"
    analysis_time: str = "17:00"


class RecommenderConfig(BaseModel):
    min_confidence: float = 0.7
    max_recommendations: int = 5


class AgentsConfig(BaseModel):
    max_concurrent: int = 3
    default_approval_tier: int = 2
    tier_overrides: dict[str, int] = Field(default_factory=dict)


class NotificationsConfig(BaseModel):
    system_tray: bool = True
    toast_notifications: bool = True
    daily_digest: bool = False


class Settings(BaseModel):
    assistant_name: str = "Amar's AI Assistant"
    log_level: str = "INFO"
    observer: ObserverConfig = Field(default_factory=ObserverConfig)
    storage: StorageConfig = Field(default_factory=StorageConfig)
    llm: LLMConfig = Field(default_factory=LLMConfig)
    learning: LearningConfig = Field(default_factory=LearningConfig)
    recommender: RecommenderConfig = Field(default_factory=RecommenderConfig)
    agents: AgentsConfig = Field(default_factory=AgentsConfig)
    notifications: NotificationsConfig = Field(default_factory=NotificationsConfig)


def load_settings(config_path: str | Path | None = None) -> Settings:
    """Load settings from YAML file, falling back to defaults."""
    if config_path is None:
        project_root = Path(__file__).parent.parent.parent
        config_path = project_root / "config" / "settings.yaml"

    config_path = Path(config_path)
    if config_path.exists():
        with open(config_path, encoding="utf-8") as f:
            raw: dict[str, Any] = yaml.safe_load(f) or {}
        return Settings(**raw)

    return Settings()


# Module-level singleton
_settings: Settings | None = None


def get_settings() -> Settings:
    """Get the global settings singleton."""
    global _settings
    if _settings is None:
        _settings = load_settings()
    return _settings
