"""Eval 共享 fixture。"""
import pytest

from koda.llm.types import Message, ToolCall


class ScriptedProvider:
    """按预设脚本依次返回响应的 Provider。"""

    def __init__(self, responses: list[Message]):
        self.responses = responses
        self.calls = 0

    async def chat(self, messages, tools):
        if self.calls >= len(self.responses):
            return Message(role="assistant", content="我完成了。")
        resp = self.responses[self.calls]
        self.calls += 1
        return resp


@pytest.fixture
def scripted_provider():
    def _make(responses: list[Message]) -> ScriptedProvider:
        return ScriptedProvider(responses)
    return _make
