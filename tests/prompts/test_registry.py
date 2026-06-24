"""PromptRegistry 测试。"""
import pytest

from koda.prompts.base import SystemPrompt, TaskPrompt, ToolPrompt
from koda.prompts.registry import PromptRegistry


@pytest.fixture
def registry():
    return PromptRegistry()


def test_registry_注册和读取(registry):
    sys = SystemPrompt(name="sys", content="system")
    registry.register(sys)
    assert registry.get_system() is sys


def test_registry_任务按名读取(registry):
    task = TaskPrompt(name="t1", content="task")
    registry.register(task)
    assert registry.get_task("t1") is task
    assert registry.get_task("missing") is None


def test_registry_同名覆盖(registry):
    t1 = TaskPrompt(name="same", content="first")
    t2 = TaskPrompt(name="same", content="second")
    registry.register(t1)
    registry.register(t2)
    assert registry.get_task("same") is t2


def test_registry_列出任务(registry):
    registry.register(TaskPrompt(name="a", content="A"))
    registry.register(TaskPrompt(name="b", content="B"))
    names = {t.name for t in registry.list_tasks()}
    assert names == {"a", "b"}


def test_registry_按工具名匹配(registry):
    p = ToolPrompt(name="tp", content="hint", tool_names=("read_file", "write_file"))
    registry.register(p)
    assert registry.get_tools(["read_file"]) == [p]
    assert registry.get_tools(["execute"]) == []
    assert registry.get_tools(["read_file", "write_file"]) == [p]


def test_registry_注册未知类型报错(registry):
    with pytest.raises(TypeError):
        registry.register("not a prompt")
