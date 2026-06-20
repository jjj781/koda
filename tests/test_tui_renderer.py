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


def test_print_stream_token_写入_stdout():
    renderer = RichRenderer()
    captured = io.StringIO()
    old_stdout = sys.stdout
    sys.stdout = captured
    try:
        renderer.print_stream_token("hello")
        renderer.print_stream_token(" world")
    finally:
        sys.stdout = old_stdout
    assert captured.getvalue() == "hello world"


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


def test_tool_spinner_上下文管理器():
    renderer = RichRenderer()
    with renderer.tool_spinner("测试中..."):
        result = "完成"
    assert result == "完成"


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
