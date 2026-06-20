from koda.llm.openai import OpenAIProvider
from koda.llm.types import Message, ToolCall, ToolResult


def test_openai_provider_初始化():
    provider = OpenAIProvider(api_key="sk-test", base_url="https://api.openai.com/v1")
    assert provider.api_key == "sk-test"


def test_to_openai_messages_转换_tool_calls():
    from koda.llm.openai import _to_openai_messages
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


def test_from_openai_response_解析_tool_calls():
    from koda.llm.openai import _from_openai_response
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
