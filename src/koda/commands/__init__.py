"""Slash command 内置命令框架。"""
from koda.commands.base import Command, CommandResult
from koda.commands.registry import CommandRegistry
from koda.commands.builtin import (
    HelpCommand,
    ModeSwitchCommand,
    SkillInvokeCommand,
    McpPromptInvokeCommand,
    CompactCommand,
    ClearCommand,
    ReviewCommand,
)

__all__ = [
    "Command",
    "CommandResult",
    "CommandRegistry",
    "HelpCommand",
    "ModeSwitchCommand",
    "SkillInvokeCommand",
    "McpPromptInvokeCommand",
    "CompactCommand",
    "ClearCommand",
    "ReviewCommand",
]
