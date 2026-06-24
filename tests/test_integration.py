"""端到端集成测试，使用脚本化 Fake Provider。"""
from koda.llm.types import Message, ToolCall
from koda.agent.loop import AgentLoop
from koda.tools.base import ToolRegistry
from koda.tools.read_file import ReadFileTool
from koda.tools.write_file import WriteFileTool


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


async def test_完整_agent_工作流_读文件_写文件(tmp_path):
    test_file = tmp_path / "target.py"
    test_file.write_text("旧内容")

    script = [
        Message(
            role="assistant",
            tool_calls=[ToolCall(id="1", name="read_file", args={"path": str(test_file)})],
        ),
        Message(
            role="assistant",
            tool_calls=[ToolCall(id="2", name="write_file", args={
                "path": str(test_file),
                "content": "新内容",
            })],
        ),
        Message(role="assistant", content="文件更新成功！"),
    ]

    provider = ScriptedProvider(script)
    tools = ToolRegistry()
    tools.register(ReadFileTool())
    tools.register(WriteFileTool())

    loop = AgentLoop(provider=provider, tools=tools, renderer=None)
    result = await loop.run("更新 target.py")

    assert result == "文件更新成功！"
    assert test_file.read_text(encoding="utf-8") == "新内容"
    assert provider.calls == 3


async def test_agent_优雅处理工具错误(tmp_path):
    script = [
        Message(
            role="assistant",
            tool_calls=[ToolCall(id="1", name="read_file", args={"path": str(tmp_path / "missing.txt")})],
        ),
        Message(role="assistant", content="文件未找到，我会处理的。"),
    ]

    provider = ScriptedProvider(script)
    tools = ToolRegistry()
    tools.register(ReadFileTool())

    loop = AgentLoop(provider=provider, tools=tools, renderer=None)
    result = await loop.run("读取 missing.txt")

    assert "文件未找到" in result
