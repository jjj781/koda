"""基于 Rich 的终端渲染器，用于 Agent 输出。"""
import re
import sys
from contextlib import contextmanager
from rich.console import Console
from rich.markdown import Markdown
from rich.syntax import Syntax
from rich.table import Table

# ANSI 转义序列
ANSI_BOLD = "\033[1m"
ANSI_BOLD_OFF = "\033[22m"
ANSI_ITALIC = "\033[3m"
ANSI_ITALIC_OFF = "\033[23m"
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
        未闭合的保留在缓冲区。支持 **粗体**、*斜体*、`行内代码`、
        ``` 代码块 ```、# 标题。代码块跨 token 累积到闭合栅栏再渲染。
        """
        renderer = _IncRenderer(self.console)
        yield renderer.add_token
        renderer.finish()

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


class _IncRenderer:
    """增量 Markdown 流式渲染器（扫描指针状态机）。

    逐 token 输入，用扫描指针单趟前进地处理缓冲区：
    TEXT 态匹配内联格式（粗体/斜体/行内代码/标题），遇到代码块开栅栏
    切到 CODE_BLOCK 态累积到闭合栅栏再用 Rich Syntax 渲染。
    未闭合的标记保留在缓冲区等下一个 token。

    状态：
      TEXT        —— 正常扫描，输出安全文本与内联格式
      CODE_BLOCK  —— 累积代码块内容到 _code_buf，直到闭合栅栏
    """

    def __init__(self, console: Console):
        self._console = console
        self._buffer = ""
        self._state = "TEXT"
        self._code_lang = ""
        self._code_buf = ""
        self._table_buf = ""
        self._at_line_start = True

    def add_token(self, text: str) -> None:
        """处理一个 token，尽可能渲染已闭合的格式。"""
        self._buffer += text
        if self._state == "CODE_BLOCK":
            self._scan_code_block()
        elif self._state == "TABLE":
            self._scan_table()
        else:
            self._scan_text()

    def finish(self) -> None:
        """流式结束，未闭合的格式按原文输出；末尾未闭合标题按标题渲染。"""
        if self._state == "CODE_BLOCK":
            # 未闭合代码块：开栅栏 + 已累积内容按原文输出
            self._emit(f"```{self._code_lang}\n{self._code_buf}")
            self._code_buf = ""
            self._code_lang = ""
            self._state = "TEXT"
        if self._state == "TABLE":
            # 未闭合表格：把已累积的行渲染（_render_table 会处理无效表格）
            if self._table_buf:
                self._render_table(self._table_buf.rstrip("\n"))
            self._table_buf = ""
            self._state = "TEXT"
        if self._buffer:
            self._flush_tail()
            self._buffer = ""
        self._at_line_start = True

    def _flush_tail(self) -> None:
        """finish 时处理残留缓冲区：尽力输出，末尾未闭合标题按标题渲染。

        流式里标题正则要求 \\n 闭合，但流末尾的标题行可能没有 \\n。
        这里扫描残留里最后一个行首 # 开头的未闭合标题，其前按原文输出，
        其后按标题渲染（到缓冲区末尾）。
        """
        buf = self._buffer
        # 找最后一个"行首 #"位置：缓冲区开头或 \n 之后的 #
        last_heading_pos = -1
        for idx in self._iter_line_starts(buf):
            if idx < len(buf) and buf[idx] == "#":
                m = re.match(r"(#{1,6})\s+(.+)", buf[idx:])
                if m:
                    last_heading_pos = idx
        if last_heading_pos == -1:
            # 无未闭合标题，整块按原文输出
            self._emit(buf)
            return
        # 前缀按原文输出（含触发标题行的 \n）
        if last_heading_pos > 0:
            self._emit(buf[:last_heading_pos])
        # 末尾标题按标题渲染
        m = re.match(r"(#{1,6})\s+(.+)", buf[last_heading_pos:])
        self._emit(f"{ANSI_BOLD}{m[2]}{ANSI_BOLD_OFF}")

    @staticmethod
    def _iter_line_starts(buf: str):
        """产出 buf 里每个行首位置：0 以及每个 \\n 之后的位置。"""
        yield 0
        for idx in range(len(buf)):
            if buf[idx] == "\n":
                yield idx + 1

    def _emit(self, text: str) -> None:
        """写 stdout 并刷新，同时更新行首标志。"""
        _write(text)
        if text:
            self._at_line_start = text.endswith("\n")

    # ------------------------------------------------------------------
    # 内部方法
    # ------------------------------------------------------------------

    def _scan_text(self) -> None:
        """TEXT 态：扫描指针 i 单趟前进，匹配内联格式或输出安全文本。"""
        i = 0
        buf = self._buffer
        n = len(buf)
        while i < n:
            consumed = self._match_one_at(buf, i)
            if consumed == 0:
                # 当前位置是未闭合的标记开头（** / * / ` / 行首 # / 开栅栏），
                # 保留尾部等下一个 token
                break
            if consumed == -1:
                # 代码块开栅栏命中：状态已切到 CODE_BLOCK，_buffer 已由
                # _scan_code_block 接管（可能含闭合后的正文），不可用旧 buf 覆盖
                return
            i += consumed
        self._buffer = buf[i:]

    def _match_one_at(self, buf: str, i: int) -> int:
        """尝试在 buf[i] 处匹配一条规则。

        返回消费的字符数（0 表示未闭合需等待）；-1 表示已切到 CODE_BLOCK 态、
        _buffer 已由 _scan_code_block 接管，调用方须立即返回不覆盖 _buffer。
        """
        # 1) 代码块开栅栏 ```lang\n
        m = re.match(r"```(\w*)\n", buf[i:])
        if m:
            self._state = "CODE_BLOCK"
            self._code_lang = m[1]
            self._code_buf = ""
            # 开栅栏之后的内容进入代码累积
            self._buffer = buf[i + m.end():]
            self._scan_code_block()
            return -1
        # 1.5) 表格入口（行首 | 且该行已完整含 \n）：切到 TABLE 态累积
        if self._at_line_start and buf[i] == "|":
            line_end = buf.find("\n", i)
            if line_end == -1:
                # 当前行未完整 → 保留等待
                return 0
            # 确认像表格行：含至少一个 | 且非空
            if "|" in buf[i:line_end] and buf[i:line_end].strip("| \t"):
                self._state = "TABLE"
                self._table_buf = ""
                # 从指针 i 起的全部内容交给 _scan_table 累积
                self._buffer = buf[i:]
                self._scan_table()
                return -1
        # 2) 标题（仅行首）#{1,6} 文本\n
        if self._at_line_start and buf[i] == "#":
            m = re.match(r"(#{1,6})\s+(.+?)(\n)", buf[i:])
            if m:
                self._emit(f"{ANSI_BOLD}{m[2]}{ANSI_BOLD_OFF}\n")
                return m.end()
            # 行首 # 但标题未闭合（缺 \n）→ 等待
            return 0
        # 3) 粗体 **...**（必须在斜体之前，避免 ** 被当 * + *bold* + *）
        m = re.match(r"\*\*(.+?)\*\*", buf[i:])
        if m:
            self._emit(f"{ANSI_BOLD}{m[1]}{ANSI_BOLD_OFF}")
            return m.end()
        # 4) 斜体 *...*（内容不含 * 和换行，不以空白开头避免误判列表/乘号）
        m = re.match(r"\*(?!\s)([^*\n]+?)\*", buf[i:])
        if m:
            self._emit(f"{ANSI_ITALIC}{m[1]}{ANSI_ITALIC_OFF}")
            return m.end()
        # 5) 行内代码 `...`
        m = re.match(r"`([^`\n]+)`", buf[i:])
        if m:
            self._emit(f"{ANSI_REVERSE}{m[1]}{ANSI_REVERSE_OFF}")
            return m.end()
        # 6) 安全文本：不跨行匹配，\n 后停下以便行首重新评估（# 可能成标题、| 成表格）
        if self._at_line_start:
            m = re.match(r"[^\n*`#|]+", buf[i:])
        else:
            m = re.match(r"[^\n*`]+", buf[i:])
        if m:
            assert m.end() > 0, "安全文本规则零宽匹配，违反指针单调推进"
            self._emit(m[0])
            return m.end()
        # 7) 单个换行：输出并标记行首，让下一轮重新评估行首标记
        if buf[i] == "\n":
            self._emit("\n")
            return 1
        # 以 * / ` / 行首 # / | 开头但未构成完整格式 → 保留等待
        return 0

    def _scan_code_block(self) -> None:
        """CODE_BLOCK 态：在 _code_buf + _buffer 里找闭合栅栏行。

        闭合栅栏：一行内容恰好为 ```（允许可选尾空白），位于 combined 开头或 \\n 之后。
        用先行断言匹配栅栏行边界，允许栅栏后有后续内容（换行或更多文本）。
        代码体内若含 ``` 行会提前闭合——与原非贪婪正则相同的限制。
        """
        combined = self._code_buf + self._buffer
        # 闭合栅栏：combined 开头（空代码块）或 \n 之后紧跟 ```，后接可选空白再接行尾/换行
        m = re.search(r"(?:^|\n)```[ \t]*(?=\n|$)", combined)
        if not m:
            # 未闭合：全部并入 _code_buf，清空 _buffer 等更多 token
            self._code_buf = combined
            self._buffer = ""
            return
        # 代码体 = 闭合栅栏之前的内容（不含触发栅栏的 \n）
        if m[0].startswith("\n"):
            code = combined[:m.start()]  # \n 之前即代码体
        else:
            code = ""  # 空代码块，combined 以 ``` 开头
        self._console.print(Syntax(code, self._code_lang or "text"))
        self._code_buf = ""
        self._code_lang = ""
        self._state = "TEXT"
        self._at_line_start = True
        # 闭合栅栏之后的文本（含栅栏后的 \n）留回 _buffer 进入 TEXT 扫描
        self._buffer = combined[m.end():]
        if self._buffer:
            self._scan_text()

    def _scan_table(self) -> None:
        """TABLE 态：累积 | 开头的完整行，遇到非 | 开头的完整行则闭合渲染。

        表格行：以 | 开头的行。非 | 开头的完整行标志着表格结束。
        最后一行若无 \\n（未完整）则保留等下个 token。
        """
        combined = self._table_buf + self._buffer
        # 找第一个非 | 开头的完整行（其 \n 位置）
        # 完整行 = 从某个 \n 之后到下一个 \n 之间的内容
        # 简化：按 \n 扫描，找首个不以 | 开头的完整行
        close_at = -1  # 非 | 行的起始位置（combined 里）
        pos = 0
        while pos < len(combined):
            nl = combined.find("\n", pos)
            if nl == -1:
                break  # 剩余是不完整行，保留等待
            line = combined[pos:nl]
            if line.startswith("|"):
                pos = nl + 1
                continue
            # 非 | 开头的完整行 → 表格在此行前结束
            close_at = pos
            break
        if close_at == -1:
            # 全是 | 行或未完整 → 累积，等更多 token
            self._table_buf = combined
            self._buffer = ""
            return
        # 表格内容 = combined[:close_at]，之后留回 _buffer
        table_text = combined[:close_at]
        self._render_table(table_text)
        self._table_buf = ""
        self._state = "TEXT"
        self._at_line_start = True
        self._buffer = combined[close_at:]
        if self._buffer:
            self._scan_text()

    def _render_table(self, table_text: str) -> None:
        """把累积的表格行用 Rich Table 渲染。

        无效表格（无分隔线行）则按原文输出，避免把正文竖线误判成表格。
        """
        lines = [ln for ln in table_text.split("\n") if ln.strip()]
        if len(lines) < 2:
            # 单行不算表格，按原文
            self._emit(table_text)
            return
        rows = [_split_table_row(ln) for ln in lines]
        # 第二行必须是分隔线（仅含 - : | 空格）
        if not _is_separator_row(rows[1]):
            self._emit(table_text)
            return
        header = rows[0]
        body = rows[2:]
        n_cols = len(header)
        table = Table(show_header=True, header_style="bold", box=None)
        for _ in range(n_cols):
            table.add_column()
        table.add_row(*[c.strip() for c in header])
        for row in body:
            # 列数对齐：不足补空，多余截断
            cells = [c.strip() for c in row[:n_cols]]
            while len(cells) < n_cols:
                cells.append("")
            table.add_row(*cells)
        self._console.print(table)
        # 表格后补一个换行与后续内容分隔（Rich Table 不带尾换行）
        self._emit("\n")


def _split_table_row(line: str) -> list[str]:
    """把表格行按 | 拆成单元格，去掉首尾空单元格（行首/行尾的 | 产生的空段）。"""
    # 去掉行首行尾的 | 再按 | 拆，避免首尾空单元格
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return s.split("|")


def _is_separator_row(cells: list[str]) -> bool:
    """判断是否为表格分隔线行：每个单元格仅含 - : 空格 且至少有一个 -。"""
    if not cells:
        return False
    for c in cells:
        stripped = c.strip()
        if not stripped:
            return False
        if not re.fullmatch(r"[-:\s]+", stripped):
            return False
        if "-" not in stripped:
            return False
    return True


def _write(text: str) -> None:
    """写 stdout 并立即刷新。"""
    sys.stdout.write(text)
    sys.stdout.flush()
