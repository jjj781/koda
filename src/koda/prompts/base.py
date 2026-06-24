"""提示词模板与类型定义。"""
from dataclasses import dataclass, field
from typing import Literal


class PromptRenderError(Exception):
    """渲染 prompt 时缺少必需变量或格式错误。"""


@dataclass(frozen=True)
class MatchRule:
    """任务 prompt 的匹配规则。

    - keyword: 当用户输入包含任一 patterns 时命中；
    - command: 当用户输入以 value 开头时命中（如 /mode refactor）。
    """

    type: Literal["keyword", "command"]
    patterns: tuple[str, ...] = ()
    value: str = ""


@dataclass(frozen=True)
class PromptTemplate:
    """提示词模板基类，支持 {{variable}} 变量替换。"""

    name: str
    content: str
    variables: tuple[str, ...] = ()
    tags: tuple[str, ...] = ()

    def render(self, variables: dict[str, str]) -> str:
        """渲染模板，返回替换后的文本。"""
        if self.variables:
            missing = [v for v in self.variables if v not in variables]
            if missing:
                raise PromptRenderError(
                    f"Prompt '{self.name}' missing variables: {missing}"
                )
        result = self.content
        for key, value in variables.items():
            result = result.replace(f"{{{{{key}}}}}", value)
        return result


@dataclass(frozen=True)
class SystemPrompt(PromptTemplate):
    """系统级 prompt，定义身份、行为和全局约束。"""

    priority: int = 100


@dataclass(frozen=True)
class TaskPrompt(PromptTemplate):
    """任务级 prompt，根据用户意图动态选择。"""

    priority: int = 50
    match_rules: tuple[MatchRule, ...] = ()


@dataclass(frozen=True)
class ToolPrompt(PromptTemplate):
    """工具级 prompt，为特定工具补充使用说明。"""

    priority: int = 20
    tool_names: tuple[str, ...] = ()
