import pytest
from koda.llm.base import AbstractProvider
from koda.llm.react import (
    ReActProvider,
    _parse_tool_calls,
    _remove_tool_call_blocks,
)
from koda.llm.types import Message, ToolCall


class FakeProvider(AbstractProvider):
    def __init__(self, response_text: str):
        self.response_text = response_text
        self.recorded_messages: list[Message] | None = None
        self.recorded_tools: list[dict] | None = None

    async def chat(self, messages: list[Message], tools: list[dict]) -> Message:
        self.recorded_messages = messages
        self.recorded_tools = tools
        return Message(role="assistant", content=self.response_text)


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


def test_parse_tool_calls_多个工具调用块():
    text = """<tool_call>{"name": "a", "args": {"x": 1}}</tool_call>
中间文本
<tool_call>{"name": "b", "args": {"y": 2}}</tool_call>"""
    calls = _parse_tool_calls(text)
    assert len(calls) == 2
    assert calls[0] == ToolCall(id="react_0", name="a", args={"x": 1})
    assert calls[1] == ToolCall(id="react_1", name="b", args={"y": 2})


def test_parse_tool_calls_畸形json被静默忽略():
    text = """<tool_call>{"name": "ok", "args": {}}</tool_call>
<tool_call>这不是 JSON</tool_call>
<tool_call>{"name": "also_ok"}</tool_call>"""
    calls = _parse_tool_calls(text)
    assert len(calls) == 2
    assert calls[0].name == "ok"
    assert calls[1].name == "also_ok"


def test_parse_tool_calls_缺少args时默认为空字典():
    text = '<tool_call>{"name": "foo"}</tool_call>'
    calls = _parse_tool_calls(text)
    assert len(calls) == 1
    assert calls[0].name == "foo"
    assert calls[0].args == {}


def test_parse_tool_calls_非字典args被替换为空字典():
    text = '<tool_call>{"name": "foo", "args": "bad"}</tool_call>'
    calls = _parse_tool_calls(text)
    assert len(calls) == 1
    assert calls[0].args == {}


def test_parse_tool_calls_缺少name或非字符串name被忽略():
    text = """<tool_call>{"args": {}}</tool_call>
<tool_call>{"name": 123, "args": {}}</tool_call>
<tool_call>{"name": "valid", "args": {}}</tool_call>"""
    calls = _parse_tool_calls(text)
    assert len(calls) == 1
    assert calls[0].name == "valid"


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


async def test_react_provider_chat_注入系统提示并解析工具调用():
    response_text = "我来读取文件。\n<tool_call>\n{\"name\": \"read_file\", \"args\": {\"path\": \"main.py\"}}\n</tool_call>\n"
    fake = FakeProvider(response_text)
    provider = ReActProvider(fake)
    tools = [
        {
            "name": "read_file",
            "description": "读取文件内容",
            "input_schema": {
                "type": "object",
                "properties": {"path": {"type": "string"}},
            },
        }
    ]

    result = await provider.chat(
        [Message(role="user", content="读一下 main.py")],
        tools=tools,
    )

    assert fake.recorded_tools == []
    assert fake.recorded_messages is not None
    assert len(fake.recorded_messages) == 2
    assert fake.recorded_messages[0].role == "system"
    system_content = fake.recorded_messages[0].content or ""
    assert "read_file" in system_content
    assert "读取文件内容" in system_content
    assert "参数 schema" in system_content
    assert fake.recorded_messages[1].role == "user"

    assert result.role == "assistant"
    assert result.tool_calls is not None
    assert len(result.tool_calls) == 1
    assert result.tool_calls[0].name == "read_file"
    assert result.tool_calls[0].args == {"path": "main.py"}
    assert result.content is not None
    assert "<tool_call>" not in result.content
    assert "我来读取文件" in result.content


async def test_react_provider_chat_空工具列表直接透传():
    fake = FakeProvider("hello")
    provider = ReActProvider(fake)
    messages = [Message(role="user", content="hi")]

    result = await provider.chat(messages, tools=[])

    assert fake.recorded_messages == messages
    assert result.content == "hello"


async def test_react_provider_chat_无工具调用时原样返回():
    fake = FakeProvider("只是普通回复，没有工具调用。")
    provider = ReActProvider(fake)
    tools = [
        {
            "name": "read_file",
            "description": "读取文件",
            "input_schema": {"type": "object"},
        }
    ]

    result = await provider.chat([Message(role="user", content="hello")], tools=tools)

    assert result.content == "只是普通回复，没有工具调用。"
    assert result.tool_calls is None
