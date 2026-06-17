import pytest
from koda.llm.base import AbstractProvider
from koda.llm.types import Message


def test_不能直接实例化抽象_provider():
    with pytest.raises(TypeError):
        AbstractProvider()


def test_具体_provider_必须实现_chat_方法():
    class Incomplete(AbstractProvider):
        pass
    with pytest.raises(TypeError):
        Incomplete()


async def test_实现了_chat_的具体_provider_可以正常工作():
    class Working(AbstractProvider):
        async def chat(self, messages, tools):
            return Message(role="assistant", content="hello")

    provider = Working()
    result = await provider.chat([Message(role="user", content="hi")], tools=[])
    assert result.role == "assistant"
    assert result.content == "hello"
