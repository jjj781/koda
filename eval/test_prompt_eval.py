"""提示词系统端到端评估。

这些测试验证默认提示词、路由和组合能正确注入到 AgentLoop 中。
提示词真实效果由 docs/prompts/eval-checklist.md 人工评估补充。
"""
import pytest

from koda.agent.loop import AgentLoop
from koda.llm.types import Message, ToolCall
from koda.tools.base import ToolRegistry
from koda.tools.execute import ExecuteTool
from koda.tools.read_file import ReadFileTool
from koda.tools.write_file import WriteFileTool


@pytest.fixture
def tools(tmp_path):
    registry = ToolRegistry()
    registry.register(ReadFileTool())
    registry.register(WriteFileTool())
    registry.register(ExecuteTool())
    return registry


def _system_msg(loop):
    assert loop.messages and loop.messages[0].role == "system"
    return loop.messages[0].content


async def test_implement_任务提示注入(tools, scripted_provider):
    provider = scripted_provider([Message(role="assistant", content="好的，我会实现它。")])
    loop = AgentLoop(provider=provider, tools=tools, renderer=None)
    await loop.run("帮我实现一个 add 函数")
    content = _system_msg(loop)
    assert "实现新功能" in content


async def test_refactor_任务提示注入(tools, scripted_provider):
    provider = scripted_provider([Message(role="assistant", content="好的，我会重构。")])
    loop = AgentLoop(provider=provider, tools=tools, renderer=None)
    await loop.run("重构这段代码")
    content = _system_msg(loop)
    assert "改进代码结构" in content


async def test_debug_任务提示注入(tools, scripted_provider):
    provider = scripted_provider([Message(role="assistant", content="好的，我会调试。")])
    loop = AgentLoop(provider=provider, tools=tools, renderer=None)
    await loop.run("修复这个 bug")
    content = _system_msg(loop)
    assert "定位并修复" in content


async def test_plan_任务提示注入(tools, scripted_provider):
    provider = scripted_provider([Message(role="assistant", content="好的，我先做计划。")])
    loop = AgentLoop(provider=provider, tools=tools, renderer=None)
    await loop.run("帮我做个实现计划")
    content = _system_msg(loop)
    assert "制定实现计划" in content


async def test_显式任务覆盖关键词(tools, scripted_provider):
    provider = scripted_provider([Message(role="assistant", content="好的。")])
    loop = AgentLoop(provider=provider, tools=tools, renderer=None)
    await loop.run("重构这段代码", explicit_task="debug")
    content = _system_msg(loop)
    assert "定位并修复" in content
    assert "改进代码结构" not in content


async def test_系统提示包含工具描述(tools, scripted_provider):
    provider = scripted_provider([Message(role="assistant", content="好的。")])
    loop = AgentLoop(provider=provider, tools=tools, renderer=None)
    await loop.run("帮我写代码")
    content = _system_msg(loop)
    assert "read_file" in content
    assert "write_file" in content


async def test_多轮对话保持系统消息在首位(tools, scripted_provider):
    provider = scripted_provider([
        Message(role="assistant", tool_calls=[
            ToolCall(id="1", name="read_file", args={"path": "/tmp/foo.py"}),
        ]),
        Message(role="assistant", content="完成了。"),
    ])
    loop = AgentLoop(provider=provider, tools=tools, renderer=None)
    await loop.run("先读文件")
    assert loop.messages[0].role == "system"
    assert loop.messages[1].role == "user"
