"""Tests for LLM client."""

from unittest.mock import MagicMock, patch

from amars_ai_assistant.llm_client import LLMClient
from amars_ai_assistant.config import LLMProviderConfig


def _make_config(**kwargs) -> LLMProviderConfig:
    defaults = {"provider": "ollama", "model": "test-model", "base_url": "http://localhost:11434"}
    defaults.update(kwargs)
    return LLMProviderConfig(**defaults)


def test_ollama_base_url_appends_v1():
    client = LLMClient(_make_config(provider="ollama", base_url="http://localhost:11434"))
    # Force client creation
    with patch("amars_ai_assistant.llm_client.OpenAI") as mock_openai:
        mock_openai.return_value = MagicMock()
        client._get_client()
        mock_openai.assert_called_once_with(api_key="ollama", base_url="http://localhost:11434/v1")


def test_openai_provider_uses_env_key():
    config = _make_config(provider="openai", api_key_env="MY_KEY")
    client = LLMClient(config)
    with patch("amars_ai_assistant.llm_client.OpenAI") as mock_openai, \
         patch.dict("os.environ", {"MY_KEY": "sk-test123"}):
        mock_openai.return_value = MagicMock()
        client._get_client()
        mock_openai.assert_called_once_with(api_key="sk-test123", base_url="https://api.openai.com/v1")


def test_chat_returns_response_text():
    config = _make_config()
    client = LLMClient(config)
    mock_client = MagicMock()
    mock_response = MagicMock()
    mock_response.choices = [MagicMock()]
    mock_response.choices[0].message.content = "Hello, world!"
    mock_client.chat.completions.create.return_value = mock_response
    client._client = mock_client

    result = client.chat("test prompt")
    assert result == "Hello, world!"


def test_chat_json_parses_response():
    config = _make_config()
    client = LLMClient(config)
    mock_client = MagicMock()
    mock_response = MagicMock()
    mock_response.choices = [MagicMock()]
    mock_response.choices[0].message.content = '{"key": "value"}'
    mock_client.chat.completions.create.return_value = mock_response
    client._client = mock_client

    result = client.chat_json("test prompt")
    assert result == {"key": "value"}


def test_chat_json_strips_code_fences():
    config = _make_config()
    client = LLMClient(config)
    mock_client = MagicMock()
    mock_response = MagicMock()
    mock_response.choices = [MagicMock()]
    mock_response.choices[0].message.content = '```json\n[1, 2, 3]\n```'
    mock_client.chat.completions.create.return_value = mock_response
    client._client = mock_client

    result = client.chat_json("test prompt")
    assert result == [1, 2, 3]


def test_is_available_returns_false_on_error():
    config = _make_config()
    client = LLMClient(config)
    mock_client = MagicMock()
    mock_client.models.list.side_effect = Exception("Connection refused")
    client._client = mock_client

    assert client.is_available() is False
