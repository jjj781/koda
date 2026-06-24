"""PromptComposer 测试。"""
import pytest

from koda.prompts.base import MatchRule, SystemPrompt, TaskPrompt, ToolPrompt
from koda.prompts.composer import PromptComposer, SessionContext
from koda.prompts.registry import PromptRegistry
from koda.prompts.router import PromptRouter


@pytest.fixture
def composer():
    registry = PromptRegistry()
    registry.register(SystemPrompt(name="sys", content="SYS {{tools}}", variables=("tools",)))
    registry.register(TaskPrompt(
        name="task1",
        content="TASK1",
        match_rules=(MatchRule(type="keyword", patterns=("t1",)),),
        tags=("task",),
    ))
    registry.register(TaskPrompt(
        name="task2",
        content="TASK2",
        priority=60,
        match_rules=(MatchRule(type="keyword", patterns=("t2",)),),
        tags=("task",),
    ))
    registry.register(ToolPrompt(name="tool-a", content="TOOL_A", tool_names=("a",), tags=("tool",)))
    registry.register(ToolPrompt(name="tool-b", content="TOOL_B", tool_names=("b",), tags=("tool",)))
    router = PromptRouter(registry, default_task="task1")
    return PromptComposer(registry, router)


def test_composer_组合_system_task(composer):
    ctx = SessionContext(tools=[], user_input="t1")
    msg = composer.compose(ctx)
    assert msg.role == "system"
    assert "SYS" in msg.content
    assert "TASK1" in msg.content


def test_composer_按关键词选任务(composer):
    ctx = SessionContext(tools=[], user_input="t2")
    msg = composer.compose(ctx)
    assert "TASK2" in msg.content
    assert "TASK1" not in msg.content


def test_composer_显式任务覆盖关键词(composer):
    ctx = SessionContext(tools=[], user_input="t2", explicit_task="task1")
    msg = composer.compose(ctx)
    assert "TASK1" in msg.content
    assert "TASK2" not in msg.content


def test_composer_工具提示只选可用工具(composer):
    ctx = SessionContext(tools=[{"name": "a"}], user_input="t1")
    msg = composer.compose(ctx)
    assert "TOOL_A" in msg.content
    assert "TOOL_B" not in msg.content


def test_composer_同tag去重保留高优先级(composer):
    registry = PromptRegistry()
    registry.register(SystemPrompt(name="sys", content="SYS"))
    registry.register(TaskPrompt(name="task", content="TASK"))
    registry.register(ToolPrompt(name="low", content="LOW", tool_names=("x",), priority=10, tags=("hint",)))
    registry.register(ToolPrompt(name="high", content="HIGH", tool_names=("x",), priority=30, tags=("hint",)))
    router = PromptRouter(registry)
    comp = PromptComposer(registry, router)
    ctx = SessionContext(tools=[{"name": "x"}], user_input="task")
    msg = comp.compose(ctx)
    assert "HIGH" in msg.content
    assert "LOW" not in msg.content


def test_composer_渲染工具变量(composer):
    ctx = SessionContext(tools=[{"name": "a", "description": "tool a", "input_schema": {}}], user_input="t1")
    msg = composer.compose(ctx)
    assert "tool a" in msg.content
