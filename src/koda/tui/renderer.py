"""基于 Rich 的终端渲染器，用于 Agent 输出。"""
import sys
from contextlib import contextmanager
from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.status import Status


class RichRenderer:
    def __init__(self):
        self.console = Console()

    def print_markdown(self, text: str) -> None:
        """用 Rich Markdown 渲染并打印文本。"""
        self.console.print(Markdown(text))

    def print_stream_token(self, text: str) -> None:
        """打印流式 token 到 stdout 并立即刷新。"""
        sys.stdout.write(text)
        sys.stdout.flush()

    def render_tool_call(self, name: str, args: dict) -> None:
        """显示工具调用面板（工具名 + 参数）。"""
        args_str = ", ".join(f"{k}={v!r}" for k, v in args.items())
        self.console.print(Panel(
            f"[bold cyan]{name}[/bold cyan]({args_str})",
            title="🔧 工具调用",
        ))

    def render_tool_result(self, result: str, is_error: bool = False) -> None:
        """显示工具执行结果面板（绿色成功 / 红色错误）。"""
        style = "red" if is_error else "green"
        preview = result[:200] + ("..." if len(result) > 200 else "")
        self.console.print(Panel(preview, title="📋 工具结果", border_style=style))

    def render_status(self, text: str) -> None:
        """显示灰色状态信息。"""
        self.console.print(f"[dim]{text}[/dim]")

    @contextmanager
    def tool_spinner(self, text: str):
        """工具执行期间的 spinner 上下文管理器。"""
        status = Status(
            f"[bold yellow]⏳ {text}[/bold yellow]",
            spinner="dots",
            console=self.console,
        )
        status.start()
        try:
            yield
        finally:
            status.stop()
