from koda.cli import create_provider
from koda.config import load_config
from koda.llm.claude import ClaudeProvider
from koda.llm.openai import OpenAIProvider
from koda.llm.react import ReActProvider


def test_create_provider_默认返回_claude():
    config = {
        "provider": "claude",
        "anthropic_api_key": "sk-ant-test",
        "anthropic_base_url": "",
        "model": "",
    }
    provider = create_provider(config)
    assert isinstance(provider, ClaudeProvider)


def test_create_provider_openai_返回_openai():
    config = {
        "provider": "openai",
        "openai_api_key": "sk-openai-test",
        "openai_base_url": "https://api.openai.com/v1",
        "model": "gpt-4o",
    }
    provider = create_provider(config)
    assert isinstance(provider, OpenAIProvider)


def test_create_provider_local_返回_react_包装_openai():
    config = {
        "provider": "local",
        "openai_api_key": "sk-local-test",
        "openai_base_url": "http://localhost:11434/v1",
        "model": "llama-3",
    }
    provider = create_provider(config)
    assert isinstance(provider, ReActProvider)
    assert isinstance(provider._inner, OpenAIProvider)


def test_create_provider_claude_空模型使用默认值():
    config = {
        "provider": "claude",
        "anthropic_api_key": "sk-ant-test",
        "anthropic_base_url": "",
        "model": "",
    }
    provider = create_provider(config)
    assert provider.model == "claude-3-5-sonnet-20241022"


def test_load_config_从环境读取_provider_和_model(monkeypatch):
    monkeypatch.setenv("KODA_PROVIDER", "openai")
    monkeypatch.setenv("KODA_MODEL", "gpt-4o-mini")
    cfg = load_config()
    assert cfg["provider"] == "openai"
    assert cfg["model"] == "gpt-4o-mini"
