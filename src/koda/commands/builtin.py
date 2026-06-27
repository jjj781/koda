"""内置 Slash 命令：mode / help / mcp。"""
from koda.commands.base import Command, CommandResult
from koda.mcp import MCPConnectionError
from koda.permissions import PermissionMode


class ModeCommand(Command):
    name = "mode"
    description = "切换权限模式"

    def __init__(self, permission_engine, interactive: bool) -> None:
        self._engine = permission_engine
        self._interactive = interactive

    async def execute(self, args: str) -> CommandResult:
        available = [m.value for m in PermissionMode]
        if not args:
            print("用法: /mode <mode>")
            print(f"可用权限模式: {', '.join(available)}")
            return CommandResult(action="handled")

        token = args.strip()
        if token not in available:
            print(f"错误：未知权限模式 '{token}'。可用模式: {', '.join(available)}")
            return CommandResult(action="handled")

        if not self._interactive and token in ("ask", "plan"):
            print("错误：非交互环境下不能切换到 ask/plan 模式。")
            return CommandResult(action="handled")

        self._engine.switch_mode(PermissionMode(token))
        print(f"已切换权限模式: {token}")
        return CommandResult(action="handled")


class HelpCommand(Command):
    name = "help"
    description = "显示可用命令"

    def __init__(self, registry) -> None:
        self._registry = registry

    async def execute(self, args: str) -> CommandResult:
        print("可用命令：")
        for cmd in self._registry.list_commands():
            print(f"  /{cmd.name:<16} {cmd.description}")

        available = [m.value for m in PermissionMode]
        print(f"\n可用权限模式: {', '.join(available)}")
        return CommandResult(action="handled")


class McpCommand(Command):
    name = "mcp"
    description = "列出/调用 MCP Prompt template"

    def __init__(self, mcp_registry) -> None:
        self._mcp = mcp_registry

    async def execute(self, args: str) -> CommandResult:
        if not args:
            return await self._list_prompts()
        return await self._call_prompt(args)

    async def _list_prompts(self) -> CommandResult:
        all_prompts = self._mcp.list_all_prompts()
        if not all_prompts:
            print("暂无可用的 MCP Prompt templates。")
        else:
            print("可用 MCP Prompt templates：")
            for srv, name, desc in all_prompts:
                desc_str = f" — {desc}" if desc else ""
                print(f"  {srv}.{name}{desc_str}")
        return CommandResult(action="handled")

    async def _call_prompt(self, args: str) -> CommandResult:
        prompt_tokens = args.split()
        server_prompt = prompt_tokens[0]
        if "." not in server_prompt:
            print("错误：格式为 /mcp <server>.<prompt> arg1=v1 ...")
            return CommandResult(action="handled")

        server_name, prompt_name = server_prompt.split(".", 1)
        prompt_args = {}
        for tok in prompt_tokens[1:]:
            if "=" in tok:
                k, v = tok.split("=", 1)
                prompt_args[k] = v

        try:
            messages = await self._mcp.get_prompt(
                server_name, prompt_name, prompt_args
            )
        except MCPConnectionError as e:
            print(f"错误: {e}")
            return CommandResult(action="handled")

        flat_text = "\n\n".join(
            f"[{m['role']}] {m['content']}" for m in messages
        )
        return CommandResult(action="inject", text=flat_text)


class SkillCommand(Command):
    name = "skill"
    description = "列出/读取 skill"

    def __init__(self, skill_registry) -> None:
        """skill_registry: koda.skills.registry.SkillRegistry 实例。"""
        self._registry = skill_registry

    async def execute(self, args: str) -> CommandResult:
        if not args:
            return self._list_skills()
        return await self._read_skill(args.strip())

    def _list_skills(self) -> CommandResult:
        if self._registry.is_empty:
            print("暂无可用 skill。")
            return CommandResult(action="handled")
        print("可用 skill：")
        for name in self._registry.names:
            desc = self._registry.get_description(name)
            desc_str = f" — {desc}" if desc else ""
            print(f"  /{name}{desc_str}")
        return CommandResult(action="handled")

    async def _read_skill(self, name: str) -> CommandResult:
        p = self._registry.get_path(name)
        if p is None:
            print(f"错误：未找到 skill '{name}'。")
            return CommandResult(action="handled")
        try:
            body = p.read_text(encoding="utf-8")
        except OSError as e:
            print(f"错误：读取 skill '{name}' 失败: {e}")
            return CommandResult(action="handled")
        return CommandResult(action="inject", text=body)

