"""提示词注册表。"""
from collections.abc import Iterable

from koda.prompts.base import SystemPrompt, TaskPrompt, ToolPrompt


class PromptRegistry:
    """注册并管理所有可用提示词。"""

    def __init__(self) -> None:
        self._system: SystemPrompt | None = None
        self._tasks: dict[str, TaskPrompt] = {}
        self._tools: dict[str, ToolPrompt] = {}

    def register(self, prompt: SystemPrompt | TaskPrompt | ToolPrompt) -> None:
        """注册提示词；同名同类型会覆盖。"""
        if isinstance(prompt, SystemPrompt):
            self._system = prompt
        elif isinstance(prompt, TaskPrompt):
            self._tasks[prompt.name] = prompt
        elif isinstance(prompt, ToolPrompt):
            for name in prompt.tool_names:
                self._tools[name] = prompt
        else:
            raise TypeError(f"Unsupported prompt type: {type(prompt)}")

    def get_system(self) -> SystemPrompt | None:
        return self._system

    def get_task(self, name: str) -> TaskPrompt | None:
        return self._tasks.get(name)

    def list_tasks(self) -> list[TaskPrompt]:
        return list(self._tasks.values())

    def get_tools(self, available: Iterable[str]) -> list[ToolPrompt]:
        """返回与可用工具名匹配的 tool prompt 列表，按注册顺序去重。"""
        seen: set[str] = set()
        result: list[ToolPrompt] = []
        for name in available:
            prompt = self._tools.get(name)
            if prompt and prompt.name not in seen:
                seen.add(prompt.name)
                result.append(prompt)
        return result
