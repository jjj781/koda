"""Rich 渲染器测试。"""
import sys
import io
from koda.tui.renderer import RichRenderer


def test_renderer_初始化创建_console():
    renderer = RichRenderer()
    assert renderer.console is not None


def test_print_markdown_渲染粗体和斜体():
    renderer = RichRenderer()
    with renderer.console.capture() as capture:
        renderer.print_markdown("**粗体** 和 *斜体*")
    output = capture.get()
    assert "粗体" in output


def test_print_markdown_渲染代码块():
    renderer = RichRenderer()
    with renderer.console.capture() as capture:
        renderer.print_markdown("```python\nprint('hello')\n```")
    output = capture.get()
    assert "hello" in output


def test_render_tool_call_显示面板():
    renderer = RichRenderer()
    with renderer.console.capture() as capture:
        renderer.render_tool_call("read_file", {"path": "test.py"})
    output = capture.get()
    assert "read_file" in output
    assert "test.py" in output


def test_render_tool_result_错误用红色():
    renderer = RichRenderer()
    with renderer.console.capture() as capture:
        renderer.render_tool_result("文件不存在", is_error=True)
    output = capture.get()
    assert "文件不存在" in output


def test_render_tool_result_成功用绿色():
    renderer = RichRenderer()
    with renderer.console.capture() as capture:
        renderer.render_tool_result("OK", is_error=False)
    output = capture.get()
    assert "OK" in output


def test_render_status_显示灰色文本():
    renderer = RichRenderer()
    with renderer.console.capture() as capture:
        renderer.render_status("正在处理...")
    output = capture.get()
    assert "正在处理" in output


# ------------------------------------------------------------------
# 增量流式渲染测试
# ------------------------------------------------------------------


def test_stream_live_粗体用_ansi_渲染():
    renderer = RichRenderer()
    captured = io.StringIO()
    old_stdout = sys.stdout
    sys.stdout = captured
    try:
        with renderer.stream_live() as add_token:
            add_token("前面 **粗体文本** 后面")
    finally:
        sys.stdout = old_stdout
    output = captured.getvalue()
    assert "粗体文本" in output
    assert "\033[1m" in output  # ANSI bold on
    assert "\033[22m" in output  # ANSI bold off


def test_stream_live_行内代码用_ansi_反向色():
    renderer = RichRenderer()
    captured = io.StringIO()
    old_stdout = sys.stdout
    sys.stdout = captured
    try:
        with renderer.stream_live() as add_token:
            add_token("运行 `pip install` 命令")
    finally:
        sys.stdout = old_stdout
    output = captured.getvalue()
    assert "pip install" in output
    assert "\033[7m" in output  # ANSI reverse on


def test_stream_live_代码块渲染():
    renderer = RichRenderer()
    with renderer.console.capture() as capture:
        with renderer.stream_live() as add_token:
            add_token("```python\nx = 1\n```")
    output = capture.get()
    assert "x = 1" in output


def test_stream_live_混合格式():
    renderer = RichRenderer()
    captured = io.StringIO()
    old_stdout = sys.stdout
    sys.stdout = captured
    try:
        with renderer.stream_live() as add_token:
            add_token("**粗体** 和 `代码` 混用")
    finally:
        sys.stdout = old_stdout
    output = captured.getvalue()
    assert "\033[1m粗体\033[22m" in output
    assert "\033[7m代码\033[27m" in output
    assert "混用" in output


def test_stream_live_不完整粗体保留缓冲区():
    """**bo 未闭合，不应被渲染为粗体，finish 时以原文输出。"""
    renderer = RichRenderer()
    captured = io.StringIO()
    old_stdout = sys.stdout
    sys.stdout = captured
    try:
        with renderer.stream_live() as add_token:
            add_token("前面 **bo")
    finally:
        sys.stdout = old_stdout
    output = captured.getvalue()
    # "前面 " 已安全输出
    assert "前面" in output
    # 未闭合的 "**bo" 在 finish 时以原文输出，但没有 ANSI 粗体标记
    assert "\033[1m" not in output  # 关键：未渲染为粗体
    assert "**bo" in output  # finish 后原文输出


def test_stream_live_不完整格式在_finish_时输出原文():
    """未闭合的格式在 finish() 时按纯文本输出。"""
    renderer = RichRenderer()
    captured = io.StringIO()
    old_stdout = sys.stdout
    sys.stdout = captured
    try:
        with renderer.stream_live() as add_token:
            add_token("**未闭合的粗体")
    finally:
        sys.stdout = old_stdout
    output = captured.getvalue()
    assert "**未闭合的粗体" in output  # finish 后原文输出


def test_stream_live_跨_token_粗体():
    """粗体跨越两个 add_token 调用时，闭合后正确渲染。"""
    renderer = RichRenderer()
    captured = io.StringIO()
    old_stdout = sys.stdout
    sys.stdout = captured
    try:
        with renderer.stream_live() as add_token:
            add_token("开始 **跨")
            add_token("越** 结束")
    finally:
        sys.stdout = old_stdout
    output = captured.getvalue()
    assert "开始" in output
    assert "\033[1m跨越\033[22m" in output
    assert "结束" in output


def test_stream_live_二级标题用_ansi_粗体渲染():
    renderer = RichRenderer()
    captured = io.StringIO()
    old_stdout = sys.stdout
    sys.stdout = captured
    try:
        with renderer.stream_live() as add_token:
            add_token("## 标题文本\n")
    finally:
        sys.stdout = old_stdout
    output = captured.getvalue()
    assert "\033[1m标题文本\033[22m" in output
    assert "##" not in output  # 标记符被剥离


def test_stream_live_标题后接正文():
    renderer = RichRenderer()
    captured = io.StringIO()
    old_stdout = sys.stdout
    sys.stdout = captured
    try:
        with renderer.stream_live() as add_token:
            add_token("### 概述\n正文内容")
    finally:
        sys.stdout = old_stdout
    output = captured.getvalue()
    assert "\033[1m概述\033[22m" in output
    assert "正文内容" in output


def test_stream_live_跨_token_标题():
    """标题文本跨 token 到达时，闭合后正确渲染。"""
    renderer = RichRenderer()
    captured = io.StringIO()
    old_stdout = sys.stdout
    sys.stdout = captured
    try:
        with renderer.stream_live() as add_token:
            add_token("# 标")
            add_token("题\n后续")
    finally:
        sys.stdout = old_stdout
    output = captured.getvalue()
    assert "\033[1m标题\033[22m" in output
    assert "后续" in output


# ------------------------------------------------------------------
# 状态机重写后的回归测试：代码块跨 token、标题不在行首、斜体
# ------------------------------------------------------------------


def test_stream_live_代码块跨_token_渲染():
    """代码块拆成多个 token 到达时，累积到闭合栅栏再用 Syntax 渲染。"""
    renderer = RichRenderer()
    with renderer.console.capture() as capture:
        with renderer.stream_live() as add_token:
            add_token("```python\n")
            add_token("x = 1\n")
            add_token("y = 2\n")
            add_token("```")
    output = capture.get()
    assert "x = 1" in output
    assert "y = 2" in output
    assert "```" not in output  # 栅栏被剥离，不出现字面 ```


def test_stream_live_正文后标题渲染():
    """正文在前、标题在新行时，标题用 ANSI 粗体渲染且 ## 被剥离。"""
    renderer = RichRenderer()
    captured = io.StringIO()
    old_stdout = sys.stdout
    sys.stdout = captured
    try:
        with renderer.stream_live() as add_token:
            add_token("这是正文\n")
            add_token("## 标题\n")
    finally:
        sys.stdout = old_stdout
    output = captured.getvalue()
    assert "这是正文" in output
    assert "\033[1m标题\033[22m" in output
    assert "##" not in output


def test_stream_live_正文内井号当纯文本():
    """非行首的 # 当纯文本输出，不触发标题渲染。"""
    renderer = RichRenderer()
    captured = io.StringIO()
    old_stdout = sys.stdout
    sys.stdout = captured
    try:
        with renderer.stream_live() as add_token:
            add_token("issue #42 是问题")
    finally:
        sys.stdout = old_stdout
    output = captured.getvalue()
    assert "#42" in output
    assert "\033[1m" not in output  # 未被当标题


def test_stream_live_斜体用_ansi_渲染():
    """*斜体* 用 ANSI 斜体转义渲染，* 标记被剥离。"""
    renderer = RichRenderer()
    captured = io.StringIO()
    old_stdout = sys.stdout
    sys.stdout = captured
    try:
        with renderer.stream_live() as add_token:
            add_token("这是 *斜体* 文本")
    finally:
        sys.stdout = old_stdout
    output = captured.getvalue()
    assert "\033[3m斜体\033[23m" in output
    assert "*斜体*" not in output  # 标记被剥离


def test_stream_live_粗体优先于斜体():
    """**bold** 不被误判为斜体。"""
    renderer = RichRenderer()
    captured = io.StringIO()
    old_stdout = sys.stdout
    sys.stdout = captured
    try:
        with renderer.stream_live() as add_token:
            add_token("**bold** text")
    finally:
        sys.stdout = old_stdout
    output = captured.getvalue()
    assert "\033[1mbold\033[22m" in output
    assert "\033[3m" not in output


def test_stream_live_跨_token_斜体():
    """斜体跨 token 到达时，闭合后正确渲染。"""
    renderer = RichRenderer()
    captured = io.StringIO()
    old_stdout = sys.stdout
    sys.stdout = captured
    try:
        with renderer.stream_live() as add_token:
            add_token("前 *斜")
            add_token("体* 后")
    finally:
        sys.stdout = old_stdout
    output = captured.getvalue()
    assert "\033[3m斜体\033[23m" in output
    assert "前" in output
    assert "后" in output


def test_stream_live_未闭合代码块_finish_输出原文():
    """未闭合代码块在 finish() 时按原文输出（开栅栏 + 已累积内容），无 Syntax 面板。"""
    renderer = RichRenderer()
    captured = io.StringIO()
    old_stdout = sys.stdout
    sys.stdout = captured
    try:
        with renderer.stream_live() as add_token:
            add_token("```python\n")
            add_token("x = 1\n")
    finally:
        sys.stdout = old_stdout
    output = captured.getvalue()
    assert "```python" in output  # 开栅栏原样输出
    assert "x = 1" in output
    assert "\033[1m" not in output  # 无格式渲染


def test_stream_live_代码块内格式不渲染():
    """代码块内的 **bold** 原样显示，不被 ANSI 渲染。"""
    renderer = RichRenderer()
    with renderer.console.capture() as capture:
        with renderer.stream_live() as add_token:
            add_token("```text\n**not bold**\n```")
    output = capture.get()
    assert "**not bold**" in output  # 原样保留
    assert "\033[1m" not in output


def test_stream_live_代码块后接正文继续渲染():
    """代码块闭合后，后续正文正常进入 TEXT 态渲染，不被代码累积吞掉。

    代码块经 Rich console 输出（console.capture 抓取），正文经 _write 到
    stdout（stdout 重定向抓取），需同时捕获两条路径。
    """
    renderer = RichRenderer()
    stdout_captured = io.StringIO()
    old_stdout = sys.stdout
    sys.stdout = stdout_captured
    try:
        with renderer.console.capture() as console_capture:
            with renderer.stream_live() as add_token:
                add_token("```python\nx = 1\n```")
                add_token("后续正文")
    finally:
        sys.stdout = old_stdout
    assert "x = 1" in console_capture.get()  # 代码块经 Rich console
    assert "后续正文" in stdout_captured.getvalue()  # 正文经 stdout


def test_stream_live_代码块闭合栅栏后紧跟换行和正文():
    """闭合栅栏后紧跟 \\n 与正文（栅栏不在 token 末尾）时仍能正确闭合。

    回归用：旧闭合正则用 $ 要求栅栏在 combined 末尾，栅栏后有 \\n正文
    时匹配失败导致代码块不闭合、内容丢失。真实 LLM 流常如此切分。
    """
    renderer = RichRenderer()
    stdout_captured = io.StringIO()
    old_stdout = sys.stdout
    sys.stdout = stdout_captured
    try:
        with renderer.console.capture() as console_capture:
            with renderer.stream_live() as add_token:
                add_token("```python\n")
                add_token("x = 1\n")
                add_token("```\n后续正文")  # 闭合栅栏后紧跟 \n 和正文
    finally:
        sys.stdout = old_stdout
    assert "x = 1" in console_capture.get()
    assert "后续正文" in stdout_captured.getvalue()
    assert "```" not in stdout_captured.getvalue()  # 栅栏不残留


def test_stream_live_行内代码跨_token():
    """行内代码跨 token 到达时，闭合后正确渲染。"""
    renderer = RichRenderer()
    captured = io.StringIO()
    old_stdout = sys.stdout
    sys.stdout = captured
    try:
        with renderer.stream_live() as add_token:
            add_token("运行 `pip")
            add_token(" install` 命令")
    finally:
        sys.stdout = old_stdout
    output = captured.getvalue()
    assert "\033[7mpip install\033[27m" in output


def test_stream_live_标题在流末尾无换行():
    """标题作为流最后一行、无 \\n 时，finish() 兜底按标题渲染。

    回归用：标题正则要求 \\n 闭合，流末尾标题无 \\n 会原样输出 ##。
    """
    renderer = RichRenderer()
    captured = io.StringIO()
    old_stdout = sys.stdout
    sys.stdout = captured
    try:
        with renderer.stream_live() as add_token:
            add_token("##")
            add_token(" 标题")
            add_token("内容")
    finally:
        sys.stdout = old_stdout
    output = captured.getvalue()
    assert "\033[1m标题内容\033[22m" in output
    assert "##" not in output


def test_stream_live_正文后标题流末尾无换行():
    """正文 + 标题在流末尾无 \\n：前缀正文输出，末尾标题渲染。"""
    renderer = RichRenderer()
    captured = io.StringIO()
    old_stdout = sys.stdout
    sys.stdout = captured
    try:
        with renderer.stream_live() as add_token:
            add_token("正文\n## ")
            add_token("标题")
    finally:
        sys.stdout = old_stdout
    output = captured.getvalue()
    assert "正文" in output
    assert "\033[1m标题\033[22m" in output
    assert "##" not in output


def test_stream_live_正文跨换行后标题不被安全文本吞掉():
    """正文行末 \\n\\n 后紧跟 ## 标题时，## 不被安全文本规则跨行吞掉。

    回归用：非行首态安全文本规则曾用 [^*`]+ 不排除 # 且跨 \\n 贪婪匹配，
    把 \\n\\n## 里的 ## 当普通文本输出，标题永不渲染。
    """
    renderer = RichRenderer()
    captured = io.StringIO()
    old_stdout = sys.stdout
    sys.stdout = captured
    try:
        with renderer.stream_live() as add_token:
            add_token("提示。")
            add_token("\n\n## 安装\n内容")
    finally:
        sys.stdout = old_stdout
    output = captured.getvalue()
    assert "提示" in output
    assert "\033[1m安装\033[22m" in output
    assert "##" not in output


def test_stream_live_表格渲染():
    """标准三行表格用 Rich Table 渲染，| 与分隔线不残留。"""
    renderer = RichRenderer()
    with renderer.console.capture() as capture:
        with renderer.stream_live() as add_token:
            add_token("| 名称 | 值 |\n")
            add_token("|---|---|\n")
            add_token("| a | b |\n")
    output = capture.get()
    assert "a" in output
    assert "b" in output
    assert "|" not in output  # 表格经 Rich Table，无字面 |


def test_stream_live_表格跨_token_按词切分():
    """表格行被按词切碎（真实 LLM 流切分）仍能识别并渲染。

    回归用：安全文本规则曾贪婪吞掉行首 | 后整行，表格入口永远不触发。
    """
    renderer = RichRenderer()
    text = "| 名称 | 值 | 说明 |\n|---|---|---|\n| host | localhost | 主机 |\n"
    stdout_captured = io.StringIO()
    old_stdout = sys.stdout
    sys.stdout = stdout_captured
    try:
        with renderer.console.capture() as console_capture:
            with renderer.stream_live() as add_token:
                toks = text.split(" ")
                for i, t in enumerate(toks):
                    add_token(t if i == 0 else " " + t)
    finally:
        sys.stdout = old_stdout
    co = console_capture.get()
    assert "host" in co
    assert "localhost" in co
    assert "|" not in stdout_captured.getvalue()  # 无 | 残留到 stdout


def test_stream_live_标题表格正文混合():
    """标题 + 空行 + 表格 + 正文混合场景全部正确渲染。"""
    renderer = RichRenderer()
    text = "## 配置项\n\n| 名称 | 值 |\n|---|---|\n| a | b |\n\n后续正文。"
    stdout_captured = io.StringIO()
    old_stdout = sys.stdout
    sys.stdout = stdout_captured
    try:
        with renderer.console.capture() as console_capture:
            with renderer.stream_live() as add_token:
                toks = text.split(" ")
                for i, t in enumerate(toks):
                    add_token(t if i == 0 else " " + t)
    finally:
        sys.stdout = old_stdout
    so = stdout_captured.getvalue()
    co = console_capture.get()
    assert "\033[1m配置项\033[22m" in so  # 标题
    assert "##" not in so
    assert "a" in co and "b" in co  # 表格
    assert "|" not in so  # 无 | 残留
    assert "后续正文" in so  # 正文


def test_stream_live_无分隔线表格按原文输出():
    """| 开头但无分隔线行（非真正表格）按原文输出，不误判。"""
    renderer = RichRenderer()
    captured = io.StringIO()
    old_stdout = sys.stdout
    sys.stdout = captured
    try:
        with renderer.stream_live() as add_token:
            add_token("| 这不是表格 |\n后续正文\n")
    finally:
        sys.stdout = old_stdout
    output = captured.getvalue()
    # 无分隔线，| 原样输出
    assert "|" in output
    assert "后续正文" in output


def test_stream_live_表格流末尾未闭合():
    """表格在流末尾未遇非 | 行结束时，finish() 兜底渲染已累积行。"""
    renderer = RichRenderer()
    with renderer.console.capture() as capture:
        with renderer.stream_live() as add_token:
            add_token("| a | b |\n")
            add_token("|---|---|\n")
            add_token("| 1 | 2 |")  # 末行无 \n，流结束
    output = capture.get()
    assert "1" in output and "2" in output


