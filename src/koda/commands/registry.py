"""命令注册表与派发器。"""
from koda.commands.base import Command, CommandResult


class CommandRegistry:
    """注册并派发 slash command。"""

    def __init__(self) -> None:
        self._commands: dict[str, Command] = {}

    def register(self, cmd: Command) -> None:
        self._commands[cmd.name] = cmd

    def route(self, name: str) -> Command | None:
        return self._commands.get(name)

    def list_commands(self) -> list[Command]:
        return list(self._commands.values())

    async def dispatch(self, user_input: str) -> CommandResult | None:
        if not user_input.startswith("/"):
            return None
        parts = user_input.split(None, 1)
        name = parts[0][1:]  # 去掉开头的 /
        args = parts[1] if len(parts) > 1 else ""
        cmd = self.route(name)
        if cmd is None:
            return None
        return await cmd.execute(args)
