import pytest
from koda.agent.compactor import Compactor, CompactorConfig
from koda.agent.token_counter import TokenCounter
from koda.llm.types import Message, ToolCall, ToolResult


def _make_big_messages(n_turns: int = 25, content_size: int = 60_000) -> list[Message]:
    msgs = [Message(role="system", content="you are koda")]
    for i in range(n_turns):
        msgs.append(Message(role="assistant", tool_calls=[ToolCall(id=str(i), name="read", args={"path": f"/f{i}"})]))
        msgs.append(Message(role="tool_result", tool_results=[ToolResult(tool_call_id=str(i), content="x" * content_size)]))
    return msgs


class FailingProvider:
    """每次调用都抛异常，触发硬裁降级。"""
    context_window = 200_000

    async def chat(self, messages, tools):
        raise ConnectionError("provider 失败")


@pytest.mark.asyncio
async def test_fallback_hard_truncate_on_provider_failure():
    """provider 抛异常时，走硬裁降级，消息缩短且不崩溃。"""
    msgs = _make_big_messages(25, 60_000)
    original_len = len(msgs)

    counter = TokenCounter()
    config = CompactorConfig(context_window=200_000, low_watermark=0.6, high_watermark=0.4)
    compactor = Compactor(FailingProvider(), counter, config)

    # 应该不抛异常（降级成功）
    await compactor.maybe_compress(msgs, [])

    # 消息缩短了（硬裁丢弃了一些 turn）
    assert len(msgs) < original_len


@pytest.mark.asyncio
async def test_fallback_preserves_system():
    """硬裁降级保留 system 消息。"""
    msgs = _make_big_messages(25, 60_000)

    counter = TokenCounter()
    config = CompactorConfig(context_window=200_000, low_watermark=0.6, high_watermark=0.4)
    compactor = Compactor(FailingProvider(), counter, config)

    await compactor.maybe_compress(msgs, [])

    assert msgs[0].role == "system"
    assert "koda" in (msgs[0].content or "")


@pytest.mark.asyncio
async def test_fallback_inserts_summary():
    """硬裁降级也会插入一条摘要消息（标记硬裁）。"""
    msgs = _make_big_messages(25, 60_000)

    counter = TokenCounter()
    config = CompactorConfig(context_window=200_000, low_watermark=0.6, high_watermark=0.4)
    compactor = Compactor(FailingProvider(), counter, config)

    await compactor.maybe_compress(msgs, [])

    # 第二条应该是 user（摘要消息，含硬裁标记）
    assert msgs[1].role == "user"
    assert "过往会话摘要" in (msgs[1].content or "")


@pytest.mark.asyncio
async def test_fallback_idempotent_when_no_turns():
    """没有 Tool turn 时，即使 provider 失败也不崩溃。"""
    msgs = [Message(role="system", content="s"), Message(role="user", content="hi")]

    counter = TokenCounter()
    config = CompactorConfig(context_window=200_000, low_watermark=0.6, high_watermark=0.4)
    compactor = Compactor(FailingProvider(), counter, config)

    original_len = len(msgs)
    await compactor.maybe_compress(msgs, [])
    assert len(msgs) == original_len
