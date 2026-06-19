import sys
from koda.tools.execute import ExecuteTool, EXECUTE_TIMEOUT


async def test_execute_运行_shell_命令():
    cmd = "echo hello"
    tool = ExecuteTool()
    result = await tool.execute(cmd=cmd)
    assert "hello" in result.lower()


async def test_execute_返回错误输出():
    tool = ExecuteTool()
    result = await tool.execute(cmd="nonexistentcommand12345")
    assert "错误" in result or "Error" in result


async def test_execute_有超时常量():
    assert EXECUTE_TIMEOUT > 0
