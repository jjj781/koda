from koda.tools.write_file import WriteFileTool


async def test_write_file_创建并写入(tmp_path):
    f = tmp_path / "output.txt"
    tool = WriteFileTool()
    result = await tool.execute(path=str(f), content="hello")
    assert f.read_text() == "hello"
    assert "OK" in result


async def test_write_file_覆盖已有文件(tmp_path):
    f = tmp_path / "existing.txt"
    f.write_text("old")
    tool = WriteFileTool()
    result = await tool.execute(path=str(f), content="new")
    assert f.read_text() == "new"
