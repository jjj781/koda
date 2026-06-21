from koda.tools.spawn_agent import SpawnAgentTool
from koda.tools.base import ToolRegistry
from koda.llm.types import Message


class EchoContentProvider:
    """把用户输入原样回显，模拟子 Agent 完成任务。"""
    async def chat(self, messages, tools):
        last = messages[-1].content or ""
        return Message(role="assistant", content=f"完成: {last}")


class FakeRegistry:
    """最小 ToolRegistry 替身——暴露 _tools 以兼容 _make_sub_tools。"""
    def __init__(self):
        self._tools: dict = {}
    def get_schemas(self):
        return []
    def route(self, name):
        raise KeyError(name)


async def test_spawn_agent_单个任务():
    tool = SpawnAgentTool(EchoContentProvider(), FakeRegistry())
    result = await tool.execute(task="修复 bug")
    assert "完成" in result


async def test_spawn_agent_并行多任务():
    tool = SpawnAgentTool(EchoContentProvider(), FakeRegistry())
    result = await tool.execute(tasks=["任务 A", "任务 B", "任务 C"])
    assert "子 Agent 1" in result
    assert "子 Agent 2" in result
    assert "子 Agent 3" in result
    assert "完成: 任务 A" in result
    assert "完成: 任务 B" in result


async def test_spawn_agent_并行子_agent_不持有_spawn_agent():
    """并行子 Agent 的工具集必须不含 spawn_agent（防子→孙递归）。"""
    class CaptureSchemasProvider:
        def __init__(self):
            self.seen_names_per_call = []
        async def chat(self, messages, tools):
            self.seen_names_per_call.append([t["name"] for t in tools])
            return Message(role="assistant", content="ok")

    class FakeSpawnTool:
        name = "spawn_agent"
        description = "x"
        parameters = {"type": "object", "properties": {}}
        async def execute(self, **kw): return ""

    class SafeTool:
        name = "read_file"
        description = "x"
        parameters = {"type": "object", "properties": {}}
        async def execute(self, **kw): return ""

    reg = ToolRegistry()
    reg.register(SafeTool())
    reg.register(FakeSpawnTool())

    cap = CaptureSchemasProvider()
    tool = SpawnAgentTool(cap, reg)
    await tool.execute(tasks=["t1", "t2"])
    # 并行执行时每个子 Agent 看到的工具都不应含 spawn_agent
    assert len(cap.seen_names_per_call) == 2
    for names in cap.seen_names_per_call:
        assert "spawn_agent" not in names
        assert "read_file" in names


async def test_spawn_agent_无参数时返回错误():
    tool = SpawnAgentTool(EchoContentProvider(), FakeRegistry())
    result = await tool.execute()
    assert "错误" in result
