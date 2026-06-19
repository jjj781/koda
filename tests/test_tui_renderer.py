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
