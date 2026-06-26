import pytest
from koda.agent.compactor import Compactor, CompactorConfig
from koda.agent.token_counter import TokenCounter
from koda.llm.types import Message, ToolCall, ToolResult, ToolCall as TC


class StubProvider:
    """不会被调用的 provider（用于测试不触发压缩的场景）。"""
    context_window = 200_000

    async def chat(self, messages, tools):
        raise AssertionError("should not be called")


def _make_messages(n_turns: int, content_size: int = 500) -> list[Message]:
    """构造含 n_turns 个 Tool turn 的消息列表（+ system + user）。"""
    msgs = [Message(role="system", content="you are koda")]
    for i in range(n_turns):
        msgs.append(Message(role="assistant", tool_calls=[ToolCall(id=str(i), name="read", args={"path": f"/f{i}"})]))
        msgs.append(Message(role="tool_result", tool_results=[ToolResult(tool_call_id=str(i), content="x" * content_size)]))
    return msgs


@pytest.mark.asyncio
async def test_no_compress_below_low_watermark():
    """总 token 低于低水位时不压缩。"""
    msgs = _make_messages(2, content_size=100)
    counter = TokenCounter()
    config = CompactorConfig(context_window=200_000, low_watermark=0.6)
    compactor = Compactor(StubProvider(), counter, config)

    before_len = len(msgs)
    await compactor.maybe_compress(msgs, [])
    assert len(msgs) == before_len  # 没变


@pytest.mark.asyncio
async def test_compress_above_low_watermark():
    """总 token 超过低水位时触发压缩（provider 成功生成摘要）。"""
    # 需要足够大的 content 让总 token 超过 low_watermark
    big_content = "x" * 60_000  # ~15000 token，30 个 turn * 15000 = 450000 > 0.6*200k
    msgs = _make_messages(30, content_size=60_000)

    summary_text = "## 用户意图\n\n测试\n\n## 决策\n\n无\n\n## 已读改文件\n\n无\n\n## 未完成\n\n无\n\n## 错误\n\n无"

    class SummaryProvider:
        context_window = 200_000
        async def chat(self, messages, tools):
            return Message(role="assistant", content=summary_text)

    counter = TokenCounter()
    config = CompactorConfig(context_window=200_000, low_watermark=0.6, high_watermark=0.4)
    compactor = Compactor(SummaryProvider(), counter, config)

    await compactor.maybe_compress(msgs, [])

    # 应该有 system + summary + kept turns
    assert msgs[0].role == "system"
    assert msgs[1].role == "user"
    assert "过往会话摘要" in (msgs[1].content or "")
    # 消息变少了（一些 turn 被压缩）
    assert len(msgs) < 2 + 30 * 2
