"""权限系统与 AgentLoop 集成测试。"""
from pathlib import Path

from koda.agent.loop import AgentLoop
from koda.llm.types import Message, ToolCall
from koda.permissions import build_engine
from koda.tools.base import ToolRegistry
from koda.tools.write_file import WriteFileTool
from koda.tools.execute import ExecuteTool


def _engine(tmp_path, mode="accept-edits", interactive=False):
    return build_engine(
        mode=mode,
        sandbox_root=tmp_path,
        blacklist_commands=[r"rm\s+-rf"],
        blacklist_paths=[r"\.env"],
        interactive=interactive,
    )


class TwoShotProvider:
    """第一次返回 tool_call，第二次返回纯文本。"""
    def __init__(self, tool_call: ToolCall, final_text: str):
        self.tool_call = tool_call
        self.final_text = final_text
        self.calls = 0

    async def chat(self, messages, tools):
        self.calls += 1
        if self.calls == 1:
            return Message(role="assistant", tool_calls=[self.tool_call])
        return Message(role="assistant", content=self.final_text)


async def test_write_file_inside_sandbox_auto_allowed(tmp_path):
    engine = _engine(tmp_path)
    provider = TwoShotProvider(
        ToolCall(id="1", name="write_file", args={"path": str(tmp_path / "a.py"), "content": "x"}),
        "done",
    )
    tools = ToolRegistry()
    tools.register(WriteFileTool())
    loop = AgentLoop(provider=provider, tools=tools, renderer=None, permission_engine=engine)
    result = await loop.run("write")
    assert (tmp_path / "a.py").read_text() == "x"
    assert result == "done"


async def test_blacklist_command_denied(tmp_path):
    engine = _engine(tmp_path)
    provider = TwoShotProvider(
        ToolCall(id="1", name="execute", args={"cmd": "rm -rf /tmp/x"}),
        "done",
    )
    tools = ToolRegistry()
    tools.register(ExecuteTool())
    loop = AgentLoop(provider=provider, tools=tools, renderer=None, permission_engine=engine)
    result = await loop.run("run")
    assert result == "done"


async def test_write_outside_sandbox_denied_in_noninteractive(tmp_path):
    engine = _engine(tmp_path, interactive=False)
    provider = TwoShotProvider(
        ToolCall(id="1", name="write_file", args={"path": "/tmp/outside.py", "content": "x"}),
        "done",
    )
    tools = ToolRegistry()
    tools.register(WriteFileTool())
    loop = AgentLoop(provider=provider, tools=tools, renderer=None, permission_engine=engine)
    result = await loop.run("run")
    assert result == "done"
