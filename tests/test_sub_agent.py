from koda.agent.sub_agent import run_sub_agent, _make_sub_tools
from koda.permissions.engine import PermissionMode
from koda.tools.base import ToolRegistry
from koda.llm.types import Message, ToolCall


class TwoStepProvider:
    """模拟子 Agent：第一轮调用工具，第二轮回复文本。"""
    def __init__(self):
        self.calls = 0

    async def chat(self, messages, tools):
        self.calls += 1
        if self.calls == 1:
            return Message(
                role="assistant",
                tool_calls=[ToolCall(id="1", name="echo", args={"text": "hi"})],
            )
        return Message(role="assistant", content="子 Agent 完成。")


class EchoTool:
    name = "echo"
    description = "回显"
    parameters = {"type": "object", "properties": {"text": {"type": "string"}}}

    async def execute(self, text=""):
        return f"ECHO: {text}"


class ExecuteTool:
    name = "execute"
    description = "x"
    parameters = {"type": "object", "properties": {}}

    async def execute(self, **kw):
        return "executed"


def _registry_with_echo():
    r = ToolRegistry()
    r.register(EchoTool())
    return r


async def test_run_sub_agent_走完工具循环():
    """子 Agent 内部完成 工具调用→执行→再回复 的两轮循环。"""
    provider = TwoStepProvider()
    tools = _registry_with_echo()
    result = await run_sub_agent("做任务", provider, tools, renderer=None)
    assert result == "子 Agent 完成。"
    assert provider.calls == 2  # 第一轮 tool_call，第二轮纯文本


def test_make_sub_tools_默认排除_spawn_agent():
    """即便父注册表含 spawn_agent，子工具集也应排除它（防递归）。"""
    class FakeSpawn:
        name = "spawn_agent"
        description = "x"
        parameters = {"type": "object", "properties": {}}
        async def execute(self, **kw): return ""

    parent = ToolRegistry()
    parent.register(EchoTool())
    parent.register(FakeSpawn())

    sub = _make_sub_tools(parent, allowed=None, permission_mode=PermissionMode.ASK)
    schemas = sub.get_schemas()
    names = [s["name"] for s in schemas]
    assert "echo" in names
    assert "spawn_agent" not in names


def test_make_sub_tools_accept_edits_默认禁用_execute():
    class ReadTool:
        name = "read_file"
        description = "x"
        parameters = {"type": "object", "properties": {}}
        async def execute(self, **kw): return ""

    parent = ToolRegistry()
    parent.register(ReadTool())
    parent.register(ExecuteTool())

    sub = _make_sub_tools(parent, allowed=None, permission_mode=PermissionMode.ACCEPT_EDITS)
    names = [s["name"] for s in sub.get_schemas()]
    assert "read_file" in names
    assert "execute" not in names


def test_make_sub_tools_白名单进一步收窄():
    class Other:
        name = "other"
        description = "x"
        parameters = {"type": "object", "properties": {}}
        async def execute(self, **kw): return ""

    parent = ToolRegistry()
    parent.register(EchoTool())
    parent.register(Other())

    sub = _make_sub_tools(parent, allowed=["echo"], permission_mode=PermissionMode.ASK)
    names = [s["name"] for s in sub.get_schemas()]
    assert names == ["echo"]


# --- Slice 0: MCP 只读判定测试 ---


class WriteTool:
    name = "write_file"
    description = "x"
    parameters = {"type": "object", "properties": {}}
    async def execute(self, **kw): return ""


class SearchTool:
    name = "search"
    description = "x"
    parameters = {"type": "object", "properties": {}}
    async def execute(self, **kw): return ""


class McpReadTool:
    name = "mcp__fs__read"
    description = "x"
    parameters = {"type": "object", "properties": {}}
    async def execute(self, **kw): return ""


class McpWriteTool:
    name = "mcp__db__write"
    description = "x"
    parameters = {"type": "object", "properties": {}}
    async def execute(self, **kw): return ""


def test_make_sub_tools_accept_edits_keeps_write_file():
    """accept-edits + readonly_judge=None：write_file 仍可进子 Agent（与现状一致）。"""
    parent = ToolRegistry()
    parent.register(WriteTool())
    parent.register(SearchTool())
    parent.register(McpWriteTool())  # 无 readonly_judge 时不算只读
    parent.register(McpReadTool())   # 无 readonly_judge 时不算只读

    sub = _make_sub_tools(parent, allowed=None, permission_mode=PermissionMode.ACCEPT_EDITS)
    names = [s["name"] for s in sub.get_schemas()]
    assert "write_file" in names
    assert "search" in names
    assert "mcp__db__write" not in names   # 不在只读名单中
    assert "mcp__fs__read" not in names    # 不在只读名单中


def test_make_sub_tools_accept_edits_with_readonly_judge():
    """readonly_judge 判定 readonly MCP 工具为只读，可进子 Agent。"""
    def judge(name: str) -> bool:
        return name.startswith("mcp__fs__")  # fs server 标了 readonly

    parent = ToolRegistry()
    parent.register(WriteTool())
    parent.register(McpReadTool())   # mcp__fs__read → judge 判为只读
    parent.register(McpWriteTool())  # mcp__db__write → judge 不判只读

    sub = _make_sub_tools(parent, allowed=None, permission_mode=PermissionMode.ACCEPT_EDITS, readonly_judge=judge)
    names = [s["name"] for s in sub.get_schemas()]
    assert "write_file" in names
    assert "mcp__fs__read" in names    # 被 judge 判为只读，可进
    assert "mcp__db__write" not in names  # 未被 judge，不进
