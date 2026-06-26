"""Command 基类与 CommandResult 定义。"""
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True)
class CommandResult:
    """命令执行结果。handled: 已自行处理, inject: 文本注入 LLM 对话。"""
    action: Literal["handled", "inject"]
    text: str = ""


class Command(ABC):
    name: str
    description: str

    @abstractmethod
    async def execute(self, args: str) -> CommandResult:
        """执行命令，args 为去除了命令名的参数字符串（无参时为空字符串）。"""
        ...
