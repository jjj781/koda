from koda.agent.compactor import Compactor
from koda.llm.types import Message, ToolCall, ToolResult


def test_group_tool_turns_basic():
    """assistant(tool_calls) + tool_result = 一组。"""
    msgs = [
        Message(role="assistant", tool_calls=[ToolCall(id="1", name="read", args={})]),
        Message(role="tool_result", tool_results=[ToolResult(tool_call_id="1", content="ok")]),
    ]
    turns = Compactor._group_tool_turns(msgs)
    assert len(turns) == 1
    assert turns[0] == [0, 1]


def test_group_tool_turns_no_tool_calls():
    """assistant 无 tool_calls 不成组。"""
    msgs = [
        Message(role="assistant", content="thinking..."),
        Message(role="user", content="next"),
    ]
    turns = Compactor._group_tool_turns(msgs)
    assert turns == []


def test_group_tool_turns_multiple_turns():
    """连续多轮正确分组。"""
    msgs = [
        Message(role="assistant", tool_calls=[ToolCall(id="1", name="a", args={})]),
        Message(role="tool_result", tool_results=[ToolResult(tool_call_id="1", content="r1")]),
        Message(role="assistant", content="step 2 done"),
        Message(role="assistant", tool_calls=[ToolCall(id="2", name="b", args={})]),
        Message(role="tool_result", tool_results=[ToolResult(tool_call_id="2", content="r2")]),
    ]
    turns = Compactor._group_tool_turns(msgs)
    assert len(turns) == 2
    assert turns[0] == [0, 1]
    assert turns[1] == [3, 4]


def test_group_tool_turns_trailing_tool_result_preserved():
    """尾部无 assistant 的 tool_result 不成组（保护不完整组）。"""
    msgs = [
        Message(role="tool_result", tool_results=[ToolResult(tool_call_id="1", content="orphan")]),
        Message(role="assistant", tool_calls=[ToolCall(id="2", name="a", args={})]),
        Message(role="tool_result", tool_results=[ToolResult(tool_call_id="2", content="ok")]),
    ]
    turns = Compactor._group_tool_turns(msgs)
    assert len(turns) == 1
    assert turns[0] == [1, 2]  # 第一个 tool_result 是孤立的，不纳入


def test_group_tool_turns_empty():
    assert Compactor._group_tool_turns([]) == []


def test_group_tool_turns_user_only():
    """纯 user/assistant(无 tool) 消息不成组。"""
    msgs = [
        Message(role="user", content="hi"),
        Message(role="assistant", content="hello"),
    ]
    assert Compactor._group_tool_turns(msgs) == []
