"""内置 Slash 命令：help + 模式/skill/MCP prompt 动态命令子类。"""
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