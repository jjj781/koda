"""流式输出和 AgentLoop 集成测试。"""
from koda.llm.types import Message, ToolCall
from koda.agent.loop import AgentLoop


class FakeStreamingProvider:
    """模拟流式 LLM：先返回 tool_call，再返回纯文本。"""
    def __init__(self):
        self.call_count = 0
        self.stream_calls = []

    async def chat_stream(self, messages, tools, on_text=None):
        self.stream_calls.append(messages)
        self.call_count += 1
        if self.call_count == 1:
            if on_text:
                on_text("让我查一下...")
            return Message(
                role="assistant",
                content="让我查一下...",
                tool_calls=[ToolCall(id="1", name="cat", args={"text": "hello"})],
            )
        if on_text:
            on_text("已获取文件，完成。")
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


class FakeRenderer:
    """记录所有渲染调用，不做实际输出。"""
    def __init__(self):
        self.stream_tokens = []
        self.tool_calls = []
        self.tool_results = []

    def stream_live(self):
        from contextlib import contextmanager
        @contextmanager
        def _cm():
            yield lambda text: self.stream_tokens.append(text)
        return _cm()

    def render_tool_call(self, name: str, args: dict):
        self.tool_calls.append((name, args))

    def render_tool_result(self, result: str, is_error: bool = False):
        self.tool_results.append((result, is_error))

    def render_status(self, text: str):
        pass

    def tool_spinner(self, text: str):
        from contextlib import nullcontext
        return nullcontext()


async def test_agent_loop_流式调用工具后返回文本():
    provider = FakeStreamingProvider()
    tools = FakeRegistry()
    renderer = FakeRenderer()
    loop = AgentLoop(provider=provider, tools=tools, renderer=renderer)

    result = await loop.run("cat hello")
    assert result == "已获取文件，完成。"
    assert provider.call_count == 2
    assert len(loop.messages) == 4  # user, assistant(tool_calls), tool_result, assistant(final)
    # 验证流式 token 被正确传递
    assert "让我查一下..." in "".join(renderer.stream_tokens)
    assert "已获取文件" in "".join(renderer.stream_tokens)
    # 验证工具调用被渲染
    assert len(renderer.tool_calls) == 1
    assert renderer.tool_calls[0][0] == "cat"
    # 验证工具结果被渲染
    assert len(renderer.tool_results) == 1
    assert "CAT: hello" in renderer.tool_results[0][0]


async def test_agent_loop_无流式时回退_chat():
    """当 provider 没有 chat_stream 时，回退到 chat()。"""

    class PlainProvider:
        async def chat(self, messages, tools):
            return Message(role="assistant", content="你好！")

    class PlainTools:
        def get_schemas(self):
            return []
        def route(self, name):
            raise KeyError(name)

    loop = AgentLoop(PlainProvider(), PlainTools(), renderer=None)
    result = await loop.run("hi")
    assert result == "你好！"
    assert len(loop.messages) == 2  # user, assistant


async def test_agent_loop_流式纯文本无工具调用():
    """流式输出纯文本（无 tool call），直接返回。"""

    class TextOnlyStreamingProvider:
        async def chat_stream(self, messages, tools, on_text=None):
            if on_text:
                on_text("今天天气不错。")
            return Message(role="assistant", content="今天天气不错。")

    class NoopTools:
        def get_schemas(self):
            return []
        def route(self, name):
            raise KeyError(name)

    renderer = FakeRenderer()
    loop = AgentLoop(TextOnlyStreamingProvider(), NoopTools(), renderer=renderer)
    result = await loop.run("天气怎么样？")
    assert result == "今天天气不错。"
    assert "今天天气不错。" in "".join(renderer.stream_tokens)


async def test_execute_tool_错误边界():
    """工具抛出异常时，is_error=True 传递给 renderer。"""

    class CrashProvider:
        def __init__(self):
            self.call_count = 0

        async def chat_stream(self, messages, tools, on_text=None):
            self.call_count += 1
            if self.call_count == 1:
                return Message(
                    role="assistant",
                    tool_calls=[ToolCall(id="e1", name="crash", args={})],
                )
            return Message(role="assistant", content="工具执行失败，我来处理。")

    class CrashTool:
        name = "crash"
        description = "会崩溃的工具"
        async def execute(self):
            raise RuntimeError("工具崩溃了")

    class CrashRegistry:
        def get_schemas(self):
            return [{"name": "crash", "description": "...", "input_schema": {}}]
        def route(self, name):
            return CrashTool()

    renderer = FakeRenderer()
    loop = AgentLoop(CrashProvider(), CrashRegistry(), renderer=renderer)
    result = await loop.run("crash it")
    # Agent 应该优雅处理错误，消息不丢
    assert result == "工具执行失败，我来处理。"
    assert len(renderer.tool_results) == 1
    assert renderer.tool_results[0][1] is True  # is_error=True
