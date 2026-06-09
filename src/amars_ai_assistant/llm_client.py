"""LLM client abstraction for Ollama and OpenAI providers."""

from __future__ import annotations

import json
import logging
import os
import threading
from typing import Any

from openai import OpenAI

from amars_ai_assistant.config import LLMProviderConfig, get_settings

logger = logging.getLogger(__name__)


class LLMClient:
    """Unified client for Ollama and OpenAI-compatible LLM providers."""

    def __init__(self, config: LLMProviderConfig | None = None) -> None:
        if config is None:
            config = get_settings().llm.primary
        self.config = config
        self._client: OpenAI | None = None
        self._lock = threading.Lock()

    def _get_client(self) -> OpenAI:
        if self._client is not None:
            return self._client
        with self._lock:
            if self._client is not None:
                return self._client

            api_key = "ollama"  # Ollama doesn't need a real key
            base_url = self.config.base_url or "http://localhost:11434"

            if self.config.provider == "openai":
                api_key = os.environ.get(self.config.api_key_env, "") or os.environ.get("OPENAI_API_KEY", "")
                if not api_key:
                    raise ValueError("OPENAI_API_KEY environment variable is required for OpenAI provider")
                base_url = "https://api.openai.com/v1"
            elif self.config.provider == "azure_openai":
                api_key = os.environ.get(self.config.api_key_env, "") or os.environ.get("AZURE_OPENAI_API_KEY", "")
                base_url = os.environ.get(self.config.endpoint_env, "") or os.environ.get("AZURE_OPENAI_ENDPOINT", "")
                if not api_key or not base_url:
                    raise ValueError("AZURE_OPENAI_API_KEY and AZURE_OPENAI_ENDPOINT environment variables are required")

            # Ollama exposes an OpenAI-compatible API at /v1
            if self.config.provider == "ollama" and not base_url.endswith("/v1"):
                base_url = base_url.rstrip("/") + "/v1"

            self._client = OpenAI(api_key=api_key, base_url=base_url)
        return self._client

    def close(self) -> None:
        """Close the underlying HTTP client."""
        with self._lock:
            if self._client is not None:
                self._client.close()
                self._client = None

    def chat(
        self,
        prompt: str,
        system: str | None = None,
        temperature: float = 0.3,
        max_tokens: int = 2000,
    ) -> str:
        """Send a chat completion request and return the response text."""
        messages: list[dict[str, str]] = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        try:
            client = self._get_client()
            response = client.chat.completions.create(
                model=self.config.model,
                messages=messages,
                temperature=temperature,
                max_tokens=max_tokens,
            )
            content = response.choices[0].message.content or ""
            logger.debug("LLM response length: %d chars", len(content))
            return content
        except Exception:
            logger.error("LLM call failed (provider=%s, model=%s)", self.config.provider, self.config.model, exc_info=True)
            raise

    def chat_json(
        self,
        prompt: str,
        system: str | None = None,
        temperature: float = 0.2,
        max_tokens: int = 2000,
    ) -> Any:
        """Send a chat request and parse the response as JSON."""
        raw = self.chat(prompt, system=system, temperature=temperature, max_tokens=max_tokens)

        # Strip markdown code fences
        text = raw.strip()
        if text.startswith("```"):
            lines = text.split("\n")
            text = "\n".join(lines[1:])
            if text.endswith("```"):
                text = text[:-3]
            text = text.strip()

        try:
            return json.loads(text)
        except json.JSONDecodeError:
            logger.error("LLM returned invalid JSON: %s", text[:200])
            raise

    def is_available(self) -> bool:
        """Check if the LLM provider is reachable."""
        try:
            client = self._get_client()
            client.models.list()
            return True
        except Exception:
            logger.debug("LLM provider not available: %s", self.config.provider)
            return False


def get_primary_client() -> LLMClient:
    """Get an LLM client using the primary provider config."""
    return LLMClient(get_settings().llm.primary)


def get_local_client() -> LLMClient:
    """Get an LLM client using the local provider config."""
    return LLMClient(get_settings().llm.local)
