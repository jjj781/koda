from koda.agent.token_counter import TokenCounter
from koda.llm.types import Message, ToolCall, ToolResult


def test_count_text_basic():
    tc = TokenCounter()
    assert tc.count_text("hello world") > 0
    assert tc.count_text("") == 0


def test_count_text_chinese():
    tc = TokenCounter()
    assert tc.count_text("你好世界") > 0


def test_count_message_user():
    tc = TokenCounter()
    msg = Message(role="user", content="hello")
    count = tc.count_message(msg)
    assert count > 4  # role overhead + content tokens


def test_count_message_with_tool_calls():
    tc = TokenCounter()
    msg = Message(
        role="assistant",
        tool_calls=[ToolCall(id="1", name="read_file", args={"path": "/tmp/test.py"})],
    )
    count = tc.count_message(msg)
    assert count > 4  # role + tool name + args


def test_count_message_with_tool_results():
    tc = TokenCounter()
    msg = Message(
        role="tool_result",
        tool_results=[ToolResult(tool_call_id="1", content="file content here")],
    )
    count = tc.count_message(msg)
    assert count > 0


def test_count_messages_multiple():
    tc = TokenCounter()
    msgs = [
        Message(role="user", content="hi"),
        Message(role="assistant", content="hello"),
    ]
    assert tc.count_messages(msgs) == sum(tc.count_message(m) for m in msgs)


def test_count_messages_empty():
    tc = TokenCounter()
    assert tc.count_messages([]) == 0


def test_count_tools_schema_empty():
    tc = TokenCounter()
    assert tc.count_tools_schema([]) == 0


def test_count_tools_schema_nonempty():
    tc = TokenCounter()
    schemas = [
        {"name": "read_file", "description": "read a file", "input_schema": {"type": "object", "properties": {"path": {"type": "string"}}}},
    ]
    count = tc.count_tools_schema(schemas)
    assert count > 0


def test_count_message_null_content():
    tc = TokenCounter()
    msg = Message(role="assistant", content=None)
    count = tc.count_message(msg)
    assert count >= 4  # just role overhead
