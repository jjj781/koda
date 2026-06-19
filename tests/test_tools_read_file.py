from koda.tools.read_file import ReadFileTool


async def test_read_file_返回文件内容(tmp_path):
    f = tmp_path / "test.txt"
    f.write_text("hello world")

    tool = ReadFileTool()
    result = await tool.execute(path=str(f))
    assert result == "hello world"


async def test_read_file_文件不存在时返回错误():
    tool = ReadFileTool()
    result = await tool.execute(path="/does/not/exist.txt")
    assert "不存在" in result or "Error" in result


async def test_read_file_文件过大时拒绝读取(tmp_path):
    f = tmp_path / "big.txt"
    f.write_text("x" * (1024 * 1024 + 1))  # 超过 1MB
    tool = ReadFileTool()
    result = await tool.execute(path=str(f))
    assert "过大" in result
