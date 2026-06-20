"""基于 Rich 的终端渲染器，用于 Agent 输出。"""
import re
import sys
from contextlib import contextmanager
from rich.console import Console
from rich.markdown import Markdown
from rich.status import Status
from rich.syntax import Syntax

# ANSI 转义序列
ANSI_BOLD = "\033[1m"
ANSI_BOLD_OFF = "\033[22m"
ANSI_REVERSE = "\033[7m"
ANSI_REVERSE_OFF = "\033[27m"


def _summarize_args(args: dict) -> str:
    """将工具参数简化为一行摘要。优先显示最有辨识度的值。"""
    # 单参数工具：直接显示值
    if len(args) == 1:
        return list(args.values())[0][:80]
    # 多参数工具：key=value 列表
    parts = [f"{k}={v!r}"[:40] for k, v in args.items()]
    return ", ".join(parts)[:100]


def _summarize_result(result: str) -> str:
    """将工具结果简化为一行摘要。"""
    first_line = result.split("\n")[0][:80]
    return first_line


class RichRenderer:
    def __init__(self):
        self.console = Console()

    def print_markdown(self, text: str) -> None:
        """用 Rich Markdown 渲染并打印文本。"""
        self.console.print(Markdown(text))

    @contextmanager
    def stream_live(self):
        """上下文管理器：增量 Markdown 流式渲染。

        用法：
            with renderer.stream_live() as add_token:
                add_token("**粗体**")
                add_token(" 后续文本")

        逐 token 解析，已闭合的格式区间立即用 ANSI 渲染输出，
        未闭合的保留在缓冲区。支持 **粗体**、`行内代码`、``` 代码块 ```。
        """
        renderer = _IncRenderer(self.console)
        yield renderer.add_token
        renderer.finish()

    def print_stream_token(self, text: str) -> None:
        """打印流式 token 到 stdout 并立即刷新（无格式，用于回退路径）。"""
        sys.stdout.write(text)
        sys.stdout.flush()

    def render_tool_call(self, name: str, args: dict) -> None:
        """显示单行工具调用开始（无面板）。"""
        args_str = _summarize_args(args)
        self.console.print(f"[bold cyan]⏳ {name}[/bold cyan] [dim]{args_str}[/dim]")

    def render_tool_result(self, result: str, is_error: bool = False) -> None:
        """显示单行工具结果（成功 ✓ / 失败 ✗）。"""
        summary = _summarize_result(result)
        if is_error:
            self.console.print(f"[red]✗[/red] [dim]{summary}[/dim]")
        else:
            self.console.print(f"[green]✓[/green] [dim]{summary}[/dim]")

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


class _IncRenderer:
    """增量 Markdown 流式渲染器。

    逐 token 输入，用正则扫描缓冲区中已闭合的格式区间，
    立即渲染输出。未闭合的格式标记保留在缓冲区直到闭合或 finish()。
    """

    def __init__(self, console: Console):
        self._console = console
        self._buffer = ""

    def add_token(self, text: str) -> None:
        """处理一个 token，尽可能渲染已闭合的格式。"""
        self._buffer += text
        self._try_flush()

    def finish(self) -> None:
        """流式结束，渲染剩余缓冲区为纯文本。"""
        self._try_flush()
        if self._buffer:
            _write(self._buffer)
            self._buffer = ""

    # ------------------------------------------------------------------
    # 内部方法
    # ------------------------------------------------------------------

    def _try_flush(self) -> None:
        """反复从缓冲区开头匹配并输出完整格式，直到无法继续。"""
        for _ in range(100):  # 安全上限，防止死循环
            before = len(self._buffer)
            self._match_one()
            if len(self._buffer) == before:
                break

    def _match_one(self) -> None:
        """尝试匹配缓冲区开头的格式或纯文本，输出后缩减缓冲区。"""
        if not self._buffer:
            return

        # 1) 代码块 ```lang\n...\n```
        m = re.match(r"```(\w*)\n(.*?)\n```", self._buffer, re.DOTALL)
        if m:
            lang = m[1] or "text"
            code = m[2]
            self._console.print(Syntax(code, lang))
            self._buffer = self._buffer[m.end():]
            return

        # 2) 标题 #{1,6} 标题文本\n（只在换行时闭合，避免跨 token 误判）
        m = re.match(r"(#{1,6})\s+(.+?)(\n)", self._buffer)
        if m:
            _write(f"{ANSI_BOLD}{m[2]}{ANSI_BOLD_OFF}\n")
            self._buffer = self._buffer[m.end():]
            return

        # 3) 粗体 **...**
        m = re.match(r"\*\*(.+?)\*\*", self._buffer)
        if m:
            _write(f"{ANSI_BOLD}{m[1]}{ANSI_BOLD_OFF}")
            self._buffer = self._buffer[m.end():]
            return

        # 4) 行内代码 `...`
        m = re.match(r"`([^`\n]+)`", self._buffer)
        if m:
            _write(f"{ANSI_REVERSE}{m[1]}{ANSI_REVERSE_OFF}")
            self._buffer = self._buffer[m.end():]
            return

        # 5) 安全纯文本：直到下一个 * ` # 之前的所有字符
        #    # 也被排除，防止标题标记符被过早输出
        m = re.match(r"[^*`#]+", self._buffer)
        if m:
            _write(m[0])
            self._buffer = self._buffer[m.end():]
            return

        # 缓冲区以 * ` # 开头，但不是完整格式 → 保留等待更多 token


def _write(text: str) -> None:
    """写 stdout 并立即刷新。"""
    sys.stdout.write(text)
    sys.stdout.flush()
