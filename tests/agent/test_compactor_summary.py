import pytest
from koda.agent.compactor import Compactor, CompactorConfig, SUMMARY_MARKER
from koda.agent.token_counter import TokenCounter
from koda.llm.types import Message, ToolCall, ToolResult


def _make_big_messages(n_turns: int = 25, content_size: int = 60_000) -> list[Message]:
    msgs = [Message(role="system", content="you are koda")]
    for i in range(n_turns):
        msgs.append(Message(role="assistant", tool_calls=[ToolCall(id=str(i), name="read", args={"path": f"/f{i}"})]))
        msgs.append(Message(role="tool_result", tool_results=[ToolResult(tool_call_id=str(i), content="x" * content_size)]))
    return msgs


@pytest.mark.asyncio
async def test_summary_inserted_after_system():
    """压缩后，摘要消息插在 system 之后。"""
    msgs = _make_big_messages(25, 60_000)

    class OKProvider:
        context_window = 200_000
        async def chat(self, messages, tools):
            return Message(role="assistant", content="摘要内容")

    counter = TokenCounter()
    config = CompactorConfig(context_window=200_000, low_watermark=0.6, high_watermark=0.4)
    compactor = Compactor(OKProvider(), counter, config)
    await compactor.maybe_compress(msgs, [])

    assert msgs[0].role == "system"
    assert msgs[1].role == "user"
    assert SUMMARY_MARKER in (msgs[1].content or "")


@pytest.mark.asyncio
async def test_rolling_summary_replaces_old():
    """第二次压缩时，旧摘要被覆盖（单条滚动）。"""
    msgs = _make_big_messages(25, 60_000)

    call_count = 0
    class OKProvider:
        context_window = 200_000
        async def chat(self, messages, tools):
            nonlocal call_count
            call_count += 1
            return Message(role="assistant", content=f"摘要 v{call_count}")

    counter = TokenCounter()
    config = CompactorConfig(context_window=200_000, low_watermark=0.6, high_watermark=0.4)
    compactor = Compactor(OKProvider(), counter, config)

    # 第一次压缩
    await compactor.maybe_compress(msgs, [])
    first_summary = msgs[1].content

    # 注入更多历史使再次超水位
    for i in range(25):
        msgs.append(Message(role="assistant", tool_calls=[ToolCall(id=f"b{i}", name="w", args={})]))
        msgs.append(Message(role="tool_result", tool_results=[ToolResult(tool_call_id=f"b{i}", content="y" * 60_000)]))

    # 第二次压缩
    await compactor.maybe_compress(msgs, [])

    # 仍然只有一条摘要消息（system + summary + ...）
    summary_count = sum(1 for m in msgs if m.role == "user" and m.content and m.content.startswith(SUMMARY_MARKER))
    assert summary_count == 1, f"应只有 1 条滚动摘要，实际 {summary_count}"
    # 摘要内容变了（被覆盖）
    assert msgs[1].content != first_summary


@pytest.mark.asyncio
async def test_summary_is_user_role():
    """摘要消息的 role 必须是 user（满足 Anthropic API 约束）。"""
    msgs = _make_big_messages(25, 60_000)

    class OKProvider:
        context_window = 200_000
        async def chat(self, messages, tools):
            return Message(role="assistant", content="summary text")

    counter = TokenCounter()
    config = CompactorConfig(context_window=200_000, low_watermark=0.6, high_watermark=0.4)
    compactor = Compactor(OKProvider(), counter, config)
    await compactor.maybe_compress(msgs, [])

    assert msgs[1].role == "user"
