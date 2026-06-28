"""内置 Slash 命令：help + 模式/skill/MCP prompt 动态命令子类。"""
import subprocess
from pathlib import Path

from koda.commands.base import Command, CommandResult
from koda.mcp import MCPConnectionError
from koda.permissions import PermissionMode


class ModeSwitchCommand(Command):
    """单个权限模式对应一个实例；name 实例化时传入对应模式名。"""

    def __init__(self, name: str, mode_enum: PermissionMode,
                 permission_engine, interactive: bool) -> None:
        self.name = name
        self.description = f"切换权限模式到 {mode_enum.value}"
        self._mode_enum = mode_enum
        self._engine = permission_engine
        self._interactive = interactive

    async def execute(self, args: str) -> CommandResult:
        if not self._interactive and self._mode_enum in (PermissionMode.ASK, PermissionMode.PLAN):
            print("错误：非交互环境下不能切换到 ask/plan 模式。")
            return CommandResult(action="handled")
        self._engine.switch_mode(self._mode_enum)
        print(f"已切换权限模式: {self._mode_enum.value}")
        return CommandResult(action="handled")


class SkillInvokeCommand(Command):
    """单个 skill 名对应一个实例；执行注入该 SKILL.md 全文。"""

    def __init__(self, skill_registry, name: str, description: str) -> None:
        self.name = name
        self.description = description
        self._registry = skill_registry

    async def execute(self, args: str) -> CommandResult:
        p = self._registry.get_path(self.name)
        if p is None:
            print(f"错误：未找到 skill '{self.name}'。")
            return CommandResult(action="handled")
        try:
            body = p.read_text(encoding="utf-8")
        except OSError as e:
            print(f"错误：读取 skill '{self.name}' 失败: {e}")
            return CommandResult(action="handled")
        return CommandResult(action="inject", text=body)


class McpPromptInvokeCommand(Command):
    """单个 MCP prompt（server.prompt）对应一个实例；调用并注入返回文本。"""

    def __init__(self, mcp_registry, server: str, prompt_name: str,
                 description: str = "") -> None:
        self.name = f"{server}.{prompt_name}"
        self.description = description or f"MCP prompt {self.name}"
        self._mcp = mcp_registry
        self._server = server
        self._prompt = prompt_name

    async def execute(self, args: str) -> CommandResult:
        prompt_args: dict[str, str] = {}
        for tok in args.split():
            if "=" in tok:
                k, v = tok.split("=", 1)
                prompt_args[k] = v
        try:
            messages = await self._mcp.get_prompt(
                self._server, self._prompt, prompt_args
            )
        except MCPConnectionError as e:
            print(f"错误: {e}")
            return CommandResult(action="handled")
        flat_text = "\n\n".join(
            f"[{m['role']}] {m['content']}" for m in messages
        )
        return CommandResult(action="inject", text=flat_text)


class HelpCommand(Command):
    name = "help"
    description = "显示可用命令"

    def __init__(self, registry) -> None:
        self._registry = registry

    async def execute(self, args: str) -> CommandResult:
        print("可用命令：")
        for cmd in self._registry.list_commands():
            print(f"  /{cmd.name:<16} {cmd.description}")
        return CommandResult(action="handled")


class CompactCommand(Command):
    """强制压缩对话历史为摘要。"""

    def __init__(self, loop, compactor, token_counter, tools_registry) -> None:
        self.name = "compact"
        self.description = "强制压缩对话历史为摘要"
        self._loop = loop
        self._compactor = compactor
        self._counter = token_counter
        self._tools = tools_registry

    async def execute(self, args: str) -> CommandResult:
        if self._compactor is None:
            print("压缩器未配置，无法执行 /compact。")
            return CommandResult(action="handled")
        schemas = self._tools.get_schemas() if self._tools else []
        before = self._counter.count_messages(self._loop.messages)
        await self._compactor.maybe_compress(self._loop.messages, schemas, force=True)
        after = self._counter.count_messages(self._loop.messages)
        print(f"压缩完成：{before} -> {after} token（{before - after} 已释放）")
        return CommandResult(action="handled")


class ClearCommand(Command):
    """清空对话历史。"""

    def __init__(self, loop) -> None:
        self.name = "clear"
        self.description = "清空对话历史"
        self._loop = loop

    async def execute(self, args: str) -> CommandResult:
        self._loop.messages = []
        print("已清空对话历史。")
        return CommandResult(action="handled")


class ReviewCommand(Command):
    """取工作区 vs HEAD 的 git diff，拼成审查指令注入 LLM。"""

    def __init__(self, cwd: Path) -> None:
        self.name = "review"
        self.description = "审查工作区未提交改动（git diff HEAD）"
        self._cwd = cwd

    async def execute(self, args: str) -> CommandResult:
        try:
            result = subprocess.run(
                ["git", "diff", "HEAD"],
                cwd=self._cwd,
                capture_output=True,
                text=True,
                check=False,
            )
        except FileNotFoundError:
            print("错误：未找到 git，无法运行 /review。")
            return CommandResult(action="handled")
        diff = result.stdout
        if not diff.strip():
            print("工作区相对 HEAD 无未提交改动。")
            return CommandResult(action="handled")
        text = (
            "请审查以下 git diff 改动，指出潜在 bug、风险点与可改进处，"
            "按文件分组给出简短意见：\n\n"
            "```diff\n" + diff + "\n```"
        )
        return CommandResult(action="inject", text=text)