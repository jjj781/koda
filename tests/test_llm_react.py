from koda.llm.react import _parse_tool_calls, _remove_tool_call_blocks


def test_parse_tool_calls_从文本中提取():
    text = """让我读一下文件。
<tool_call>
{"name": "read_file", "args": {"path": "main.py"}}
</tool_call>"""
    calls = _parse_tool_calls(text)
    assert len(calls) == 1
    assert calls[0].name == "read_file"
    assert calls[0].args == {"path": "main.py"}


def test_parse_tool_calls_无调用时返回空列表():
    calls = _parse_tool_calls("只是一段文本，没有工具调用。")
    assert calls == []


def test_remove_tool_call_blocks_去除_xml_块():
    text = """前面
<tool_call>
{"name": "x", "args": {}}
</tool_call>
后面"""
    result = _remove_tool_call_blocks(text)
    assert "前面" in result
    assert "后面" in result
    assert "tool_call" not in result
