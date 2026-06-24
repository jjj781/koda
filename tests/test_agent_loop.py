from koda.llm.types import Message, ToolCall
from koda.agent.loop import AgentLoop


class FakeProvider:
    """模拟 LLM：先调用工具，再回复文本。"""
    def __init__(self):
        self.call_count = 0

    async def chat(self, messages, tools):
        self.call_count += 1
        if self.call_count == 1:
            return Message(
                role="assistant",
                tool_calls=[ToolCall(id="1", name="cat", args={"text": "hello"})],
            )
        return Message(role="assistant", content="已获取文件，完成。")


class FakeTool:
    name = "cat"
    description = "打印文本"

    async def execute(self, text=""):
        return f"CAT: {text}"


class FakeRegistry:
    def get_schemas(self):
        return [{"name": "cat", "description": "打印文本", "input_schema": {}}]

    def route(self, name):
        return FakeTool()


async def test_agent_loop_调用工具后回复文本():
    provider = FakeProvider()
    tools = FakeRegistry()
    loop = AgentLoop(provider=provider, tools=tools, renderer=None)

    result = await loop.run("cat hello")
    assert result == "已获取文件，完成。"
    assert provider.call_count == 2
    assert len(loop.messages) == 5  # system, user, assistant(tool_calls), tool_result, assistant(final)


async def test_agent_loop_无工具调用时直接返回文本():
    class DirectProvider:
        async def chat(self, messages, tools):
            return Message(role="assistant", content="你好！")

    tools = FakeRegistry()
    loop = AgentLoop(provider=DirectProvider(), tools=tools, renderer=None)
    result = await loop.run("hi")
    assert result == "你好！"
    assert len(loop.messages) == 3  # system, user, assistant


class NoopTools:
    def get_schemas(self):
        return []
    def route(self, name):
        raise KeyError(name)


async def test_agent_loop_错误后重试最终成功():
    class FailingThenWorkingProvider:
        def __init__(self):
            self.attempts = 0

        async def chat(self, messages, tools):
            self.attempts += 1
            if self.attempts < 3:
                raise ConnectionError("临时故障")
            return Message(role="assistant", content="终于成功了")

    loop = AgentLoop(FailingThenWorkingProvider(), NoopTools(), None)
    result = await loop.run("test")
    assert result == "终于成功了"
