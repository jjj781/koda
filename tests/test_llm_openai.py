import json
import os
import pytest
from koda.llm.openai import OpenAIProvider, _to_openai_messages, _to_openai_tools, _from_openai_response
from koda.llm.types import Message, ToolCall, ToolResult


def test_openai_provider_初始化():
    provider = OpenAIProvider(api_key="sk-test")
    assert provider.api_key == "sk-test"
    assert provider.model == "gpt-4o"


def test_to_openai_messages_转换普通消息():
    msgs = [
        Message(role="system", content="You are helpful"),
        Message(role="user", content="hi"),
        Message(role="assistant", content="Hello"),
    ]
    result = _to_openai_messages(msgs)
    assert result == [
        {"role": "system", "content": "You are helpful"},
        {"role": "user", "content": "hi"},
        {"role": "assistant", "content": "Hello"},
    ]


def test_to_openai_messages_转换_tool_calls():
    msgs = [
        Message(role="user", content="hi"),
        Message(role="assistant", content=None, tool_calls=[
            ToolCall(id="abc", name="read_file", args={"path": "test.py"})
        ]),
        Message(role="tool_result", tool_results=[
            ToolResult(tool_call_id="abc", content="文件内容")
        ]),
    ]
    result = _to_openai_messages(msgs)
    assert len(result) == 3
    assert result[0] == {"role": "user", "content": "hi"}
    assert result[1]["role"] == "assistant"
    assert result[1]["content"] is None
    assert len(result[1]["tool_calls"]) == 1
    assert result[1]["tool_calls"][0]["id"] == "abc"
    assert result[1]["tool_calls"][0]["type"] == "function"
    assert result[1]["tool_calls"][0]["function"]["name"] == "read_file"
    assert json.loads(result[1]["tool_calls"][0]["function"]["arguments"]) == {"path": "test.py"}
    assert result[2] == {"role": "tool", "tool_call_id": "abc", "content": "文件内容"}


def test_to_openai_tools_转换():
    tools = [
        {
            "name": "read_file",
            "description": "Read a file",
            "input_schema": {"type": "object", "properties": {"path": {"type": "string"}}},
        }
    ]
    result = _to_openai_tools(tools)
    assert result == [{
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Read a file",
            "parameters": {"type": "object", "properties": {"path": {"type": "string"}}},
        },
    }]


def test_from_openai_response_解析_tool_calls():
    msg = type("FakeMsg", (), {
        "content": "Hello",
        "tool_calls": [
            type("FakeTC", (), {
                "id": "t1",
                "function": type("FakeFunc", (), {"name": "read", "arguments": '{"path": "x"}'})(),
            })()
        ],
    })()
    response = type("FakeResponse", (), {"choices": [type("FakeChoice", (), {"message": msg})()]})()
    result = _from_openai_response(response)
    assert result.role == "assistant"
    assert result.content == "Hello"
    assert len(result.tool_calls) == 1
    assert result.tool_calls[0].name == "read"
    assert result.tool_calls[0].args == {"path": "x"}


def test_from_openai_response_空内容返回_none():
    msg = type("FakeMsg", (), {"content": "", "tool_calls": None})()
    response = type("FakeResponse", (), {"choices": [type("FakeChoice", (), {"message": msg})()]})()
    result = _from_openai_response(response)
    assert result.content is None


def test_from_openai_response_json_解析失败时默认空字典():
    msg = type("FakeMsg", (), {
        "content": None,
        "tool_calls": [
            type("FakeTC", (), {
                "id": "t2",
                "function": type("FakeFunc", (), {"name": "broken", "arguments": "not-json"})(),
            })()
        ],
    })()
    response = type("FakeResponse", (), {"choices": [type("FakeChoice", (), {"message": msg})()]})()
    result = _from_openai_response(response)
    assert result.tool_calls[0].args == {}


@pytest.mark.skipif(
    not os.getenv("OPENAI_API_KEY"),
    reason="需要有效的 OPENAI_API_KEY",
)
@pytest.mark.asyncio
async def test_openai_provider_发送消息并返回响应():
    provider = OpenAIProvider(api_key=os.getenv("OPENAI_API_KEY", ""))
    messages = [Message(role="user", content="Say hello")]
    response = await provider.chat(messages, tools=[])

    assert isinstance(response, Message)
    assert response.role == "assistant"
    assert response.content is not None
    assert "hello" in response.content.lower()
