from koda.cli import create_provider, _print_response
from koda.config import load_config
from koda.llm.claude import ClaudeProvider
from koda.llm.openai import OpenAIProvider
from koda.llm.react import ReActProvider
import io
import sys


def _capture_stdout(func, *args, **kwargs) -> str:
    captured = io.StringIO()
    old_stdout = sys.stdout
    sys.stdout = captured
    try:
        func(*args, **kwargs)
    finally:
        sys.stdout = old_stdout
    return captured.getvalue()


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


def test_create_provider_local_默认_base_url_返回_none_并提示错误(capsys):
    config = {
        "provider": "local",
        "openai_api_key": "sk-local-test",
        "openai_base_url": "https://api.openai.com/v1",
        "model": "llama-3",
    }
    provider = create_provider(config)
    assert provider is None
    captured = capsys.readouterr()
    assert "使用 local provider 时必须设置 OPENAI_BASE_URL" in captured.out


def test_create_provider_local_空_base_url_返回_none_并提示错误(capsys):
    config = {
        "provider": "local",
        "openai_api_key": "sk-local-test",
        "openai_base_url": "",
        "model": "llama-3",
    }
    provider = create_provider(config)
    assert provider is None
    captured = capsys.readouterr()
    assert "使用 local provider 时必须设置 OPENAI_BASE_URL" in captured.out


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


def test_create_provider_local_自定义_base_url_返回_react():
    config = {
        "provider": "local",
        "openai_api_key": "",
        "openai_base_url": "http://127.0.0.1:8000/v1",
        "model": "qwen2.5",
    }
    provider = create_provider(config)
    assert isinstance(provider, ReActProvider)
    assert isinstance(provider._inner, OpenAIProvider)
    assert provider._inner.model == "qwen2.5"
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


def test_print_response_流式_provider_只换行不重复内容():
    class StreamingProvider:
        async def chat_stream(self, messages, tools, on_text=None):
            pass

    output = _capture_stdout(_print_response, StreamingProvider(), "已流式输出")
    assert output == "\n"
    assert "已流式输出" not in output


def test_print_response_非流式_provider_打印完整响应():
    class PlainProvider:
        async def chat(self, messages, tools):
            pass

    output = _capture_stdout(_print_response, PlainProvider(), "完整回答")
    assert output == "\n完整回答\n"


def test_print_response_空响应_非流式_provider_只换行():
    class PlainProvider:
        async def chat(self, messages, tools):
            pass

    output = _capture_stdout(_print_response, PlainProvider(), None)
    assert output == "\n"


def test_print_response_空响应_流式_provider_只换行():
    class StreamingProvider:
        async def chat_stream(self, messages, tools, on_text=None):
            pass

    output = _capture_stdout(_print_response, StreamingProvider(), None)
    assert output == "\n"
