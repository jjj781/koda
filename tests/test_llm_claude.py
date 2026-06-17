import os
import pytest
from koda.llm.claude import ClaudeProvider
from koda.llm.types import Message


def test_claude_provider_用_api_key_初始化():
    provider = ClaudeProvider(api_key="sk-ant-test")
    assert provider.api_key == "sk-ant-test"


@pytest.mark.skipif(
    not os.getenv("ANTHROPIC_API_KEY"),
    reason="需要有效的 ANTHROPIC_API_KEY",
)
@pytest.mark.asyncio
async def test_claude_provider_发送消息并返回响应():
    provider = ClaudeProvider(api_key=os.getenv("ANTHROPIC_API_KEY", ""))
    messages = [Message(role="user", content="Say hello")]
    response = await provider.chat(messages, tools=[])

    assert isinstance(response, Message)
    assert response.role == "assistant"
    assert response.content is not None
    assert "hello" in response.content.lower()
