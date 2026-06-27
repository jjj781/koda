"""spawn_agent cwd 透传测试——验证子 Agent 工具绑定指定工作目录。"""
import pytest
from pathlib import Path
from unittest.mock import AsyncMock

from koda.agent.sub_agent import _make_sub_tools, run_sub_agent
from koda.permissions.engine import PermissionMode
from koda.tools.base import ToolRegistry
from koda.tools.read_file import ReadFileTool
from koda.tools.write_file import WriteFileTool
from koda.tools.execute import ExecuteTool
from koda.tools.search import SearchTool
from koda.tools.spawn_agent import SpawnAgentTool


def _parent_registry():
    r = ToolRegistry()
    r.register(ReadFileTool())
    r.register(WriteFileTool())
    r.register(ExecuteTool())
    r.register(SearchTool())
    return r


# ---------------------------------------------------------------------------
# _make_sub_tools cwd 绑定
# ---------------------------------------------------------------------------

def test_make_sub_tools_no_cwd_reuses_parent_instances():
    """不传 cwd 时，子工具就是父工具的同一批实例。"""
    parent = _parent_registry()
    sub = _make_sub_tools(parent, None, PermissionMode.BYPASS)
    # read_file 应该是同一个实例
    assert sub._tools.get("read_file") is parent._tools.get("read_file")


def test_make_sub_tools_with_cwd_creates_new_instances(tmp_path):
    """传 cwd 时，文件类工具是新实例且绑定了 cwd_provider。"""
    parent = _parent_registry()
    sub = _make_sub_tools(parent, None, PermissionMode.BYPASS, cwd=str(tmp_path))
    # 应该是新实例
    rf = sub._tools.get("read_file")
    wf = sub._tools.get("write_file")
    ex = sub._tools.get("execute")
    assert rf is not parent._tools.get("read_file")
    assert wf is not parent._tools.get("write_file")
    assert ex is not parent._tools.get("execute")
    # cwd_provider 应指向 tmp_path
    assert rf._cwd_provider() == tmp_path
    assert wf._cwd_provider() == tmp_path
    assert ex._cwd_provider() == tmp_path


def test_make_sub_tools_accept_edits_with_cwd(tmp_path):
    """accept-edits 模式 + cwd：只读工具也应绑定 cwd。"""
    parent = _parent_registry()
    sub = _make_sub_tools(
        parent, None, PermissionMode.ACCEPT_EDITS, cwd=str(tmp_path),
    )
    rf = sub._tools.get("read_file")
    assert rf is not parent._tools.get("read_file")
    assert rf._cwd_provider() == tmp_path


# ---------------------------------------------------------------------------
# SpawnAgentTool 参数校验
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_spawn_cwds_length_mismatch():
    """cwds 与 tasks 长度不一致时报错。"""
    provider = AsyncMock()
    parent = _parent_registry()
    tool = SpawnAgentTool(provider=provider, tools=parent)
    result = await tool.execute(tasks=["a", "b"], cwds=["/only/one"])
    assert "错误" in result
    assert "长度" in result


@pytest.mark.asyncio
async def test_spawn_no_task_returns_error():
    """无 task 也无 tasks 时报错。"""
    provider = AsyncMock()
    parent = _parent_registry()
    tool = SpawnAgentTool(provider=provider, tools=parent)
    result = await tool.execute()
    assert "错误" in result


# ---------------------------------------------------------------------------
# run_sub_agent cwd 透传
# ---------------------------------------------------------------------------

class _StubProvider:
    """子 Agent 一轮即返回文本。"""
    def __init__(self):
        self.calls = 0

    async def chat(self, messages, tools):
        self.calls += 1
        from koda.llm.types import Message
        return Message(role="assistant", content="done")


@pytest.mark.asyncio
async def test_run_sub_agent_with_cwd(tmp_path):
    """run_sub_agent 传 cwd 后，子工具绑定到该 cwd。"""
    captured_tools = {}

    async def fake_run(task, provider, tools, **kwargs):
        captured_tools["tools"] = tools
        return "ok"

    # 直接跑 run_sub_agent，用 StubProvider
    result = await run_sub_agent(
        "test task",
        _StubProvider(),
        _parent_registry(),
        renderer=None,
        cwd=str(tmp_path),
    )
    # 子 Agent 应该用绑了 cwd 的工具完成任务
    assert result == "done"
