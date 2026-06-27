"""prompt_toolkit 补全器：仅在输入以 '/' 起始时给出命令候选。"""
from prompt_toolkit.completion import Completer, Completion


class SlashCompleter(Completer):
    """补全菜单仅在当前输入以 '/' 开头且仍在命令名段（无空格）时给出候选，
    每条候选的 display_meta 即 Command.description。"""

    def __init__(self, registry) -> None:
        self._registry = registry

    def get_completions(self, document, complete_event):
        text = document.text_before_cursor
        if not text.startswith("/"):
            return
        prefix = text[1:]
        if " " in prefix:  # 已进入参数段，不补命令名
            return
        for cmd in self._registry.list_commands():
            if cmd.name.startswith(prefix):
                yield Completion(
                    "/" + cmd.name,
                    start_position=-len(text),
                    display=cmd.name,
                    display_meta=cmd.description or "",
                )
