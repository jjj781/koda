from koda.tools.search import SearchTool


async def test_search_grep_找到匹配(tmp_path):
    f = tmp_path / "code.py"
    f.write_text("def hello():\n    pass\n")
    tool = SearchTool()
    result = await tool.execute(pattern="def hello", path=str(tmp_path), mode="grep")
    assert "code.py" in result
    assert "def hello" in result


async def test_search_grep_无匹配(tmp_path):
    f = tmp_path / "code.py"
    f.write_text("x = 1\n")
    tool = SearchTool()
    result = await tool.execute(pattern="nothinghere", path=str(tmp_path), mode="grep")
    assert "未找到" in result or "No matches" in result or result == ""


async def test_search_glob_找到文件(tmp_path):
    (tmp_path / "a.py").write_text("x")
    (tmp_path / "b.js").write_text("y")
    tool = SearchTool()
    result = await tool.execute(pattern="*.py", path=str(tmp_path), mode="glob")
    assert "a.py" in result
    assert "b.js" not in result
