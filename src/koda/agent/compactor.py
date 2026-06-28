"""上下文压缩器（Compactor）——在 Token 预算内长时间运行。"""
import json
from dataclasses import dataclass

from koda.agent.token_counter import TokenCounter
from koda.llm.types import Message, ToolResult
from koda.prompts.defaults.compaction import COMPACTION_SUMMARY_PROMPT

SUMMARY_MARKER = "[过往会话摘要]"


@dataclass
class CompactorConfig:
    context_window: int
    low_watermark: float = 0.6    # 总 token 超过此比例时触发压缩
    high_watermark: float = 0.4   # 压缩后回落到此比例以下
    max_summary_input_turns: int = 20  # 单次摘要最多喂多少 Tool turn


class Compactor:
    """会话上下文压缩器，按 Token 预算主动压缩旧 Tool turn 为摘要。

    仅主 Agent 注入；子 Agent 走默认不压缩路径（Compactor=None）。
    摘要调用失败时回退到硬裁降级。
    """

    def __init__(
        self,
        provider,
        token_counter: TokenCounter,
        config: CompactorConfig,
        renderer=None,
    ) -> None:
        self._provider = provider
        self._counter = token_counter
        self._config = config
        self._renderer = renderer

    async def maybe_compress(
        self, messages: list[Message], tools_schemas: list[dict],
        force: bool = False,
    ) -> None:
        """原地压缩 messages：超过低水位时压缩最旧 Tool turn，回落到高水位以下。

        压缩逻辑：
        1. 计算总 token（system + messages + tools schema）
        2. 未达低水位则直接返回（force=True 时跳过此检查）
        3. 从最旧开始取 Tool turn，直到压掉后总 token <= 高水位 * 窗口
        4. 调 provider 生成摘要，失败则硬裁降级
        5. 插入单条滚动摘要消息（role=user）
        force=True 时绕过水位线检查，强制压缩最旧 Tool turn。
        """
        if not messages:
            return

        total = self._count_total(messages, tools_schemas)
        window = self._config.context_window
        low_bound = int(window * self._config.low_watermark)

        if total <= low_bound and not force:
            return

        # 找到系统消息（messages[0] 如果是 system）和可压缩区域的起始位置
        system_prefix: list[Message] = []
        start_idx = 0
        if messages and messages[0].role == "system":
            system_prefix = [messages[0]]
            start_idx = 1

        # 检查是否有现有滚动摘要（第二条消息、且含标记）
        old_summary_text: str | None = None
        summary_end_idx = start_idx
        if (
            start_idx < len(messages)
            and messages[start_idx].role == "user"
            and messages[start_idx].content
            and messages[start_idx].content.startswith(SUMMARY_MARKER)
        ):
            old_summary_text = messages[start_idx].content
            summary_end_idx = start_idx + 1

        # 分组：从 summary_end_idx 开始的可压缩消息
        compressible = messages[summary_end_idx:]
        turns = self._group_tool_turns(compressible)
        if not turns:
            return

        # 从最旧开始取 turn，直到压掉后降到高水位
        high_bound = int(window * self._config.high_watermark)
        tokens_to_free = total - high_bound
        if tokens_to_free <= 0 and not force:
            return

        freed = 0
        take_count = 0
        for turn_indices in turns:
            if take_count >= self._config.max_summary_input_turns:
                break
            if freed >= tokens_to_free and not force:
                break
            turn_msgs = [compressible[i] for i in turn_indices]
            freed += self._counter.count_messages(turn_msgs)
            take_count += 1

        if take_count == 0:
            return

        # 取出要压缩的轮次和保留的消息
        taken_turns_flat: list[int] = []
        for turn_indices in turns[:take_count]:
            taken_turns_flat.extend(turn_indices)
        taken_set = set(taken_turns_flat)
        kept_compressible = [m for i, m in enumerate(compressible) if i not in taken_set]

        turns_to_compress: list[list[Message]] = [
            [compressible[i] for i in turn_indices]
            for turn_indices in turns[:take_count]
        ]

        # 调用 provider 生成摘要，失败则硬裁降级
        summary_text: str
        try:
            summary_text = await self._generate_summary(old_summary_text, turns_to_compress)
        except Exception:
            summary_text = self._build_hard_summary(turns_to_compress)
            if self._renderer:
                self._renderer.render_status(
                    f"压缩失败，已硬裁 {take_count} 个工具轮次作为摘要"
                )

        # 构造滚动摘要消息并原地替换 messages
        summary_msg = Message(role="user", content=f"{summary_marker(summary_text)}")
        messages[:] = system_prefix + [summary_msg] + kept_compressible

        if self._renderer:
            self._renderer.render_status(
                f"上下文压缩：{take_count} 个工具轮次已摘要，约释放 {freed} token"
            )

    # --- 内部方法 ---

    def _count_total(
        self, messages: list[Message], tools_schemas: list[dict]
    ) -> int:
        return (
            self._counter.count_messages(messages)
            + self._counter.count_tools_schema(tools_schemas)
        )

    @staticmethod
    def _group_tool_turns(messages: list[Message]) -> list[list[int]]:
        """将消息按 Tool turn 分组：assistant(tool_calls) + 紧随的 tool_result(s)。

        返回索引组列表，按时间顺序排列。
        assistant 无 tool_calls 不成组（压缩无意义）；
        尾部不完整组（有 tool_result 但无对应 assistant）保留不压。
        """
        turns: list[list[int]] = []
        i = 0
        n = len(messages)
        while i < n:
            msg = messages[i]
            if msg.role == "assistant" and msg.tool_calls:
                # 收集此 assistant + 紧随的所有 tool_result
                turn = [i]
                j = i + 1
                while j < n and messages[j].role == "tool_result":
                    turn.append(j)
                    j += 1
                turns.append(turn)
                i = j
            else:
                i += 1
        return turns

    async def _generate_summary(
        self, old_summary: str | None, turns: list[list[Message]]
    ) -> str:
        """调用 provider 生成五要素摘要。

        构造摘要提示词系统消息 + 被压轮次文本，传 tools=[] 进行纯文本生成。
        """
        turns_text_parts: list[str] = []
        for turn_msgs in turns:
            for msg in turn_msgs:
                turns_text_parts.append(_format_message_for_summary(msg))
        turns_text = "\n".join(turns_text_parts)

        conv_parts: list[str] = []
        if old_summary:
            conv_parts.append(f"## 旧摘要\n\n{old_summary}")
        conv_parts.append(f"## 待压缩的对话历史\n\n{turns_text}")
        conversation = "\n\n".join(conv_parts)

        system_content = COMPACTION_SUMMARY_PROMPT.render({"conversation": conversation})
        summary_messages = [
            Message(role="system", content=system_content),
            Message(role="user", content="请压缩以上对话历史。"),
        ]

        response = await self._provider.chat(summary_messages, tools=[])
        return response.content or ""

    @staticmethod
    def _build_hard_summary(turns: list[list[Message]]) -> str:
        """硬裁降级：从 Tool turn 提取关键信息，不调用 LLM。"""
        parts: list[str] = []
        for turn_msgs in turns:
            for msg in turn_msgs:
                if msg.role == "assistant" and msg.tool_calls:
                    for tc in msg.tool_calls:
                        args_brief = json.dumps(tc.args, ensure_ascii=False)
                        if len(args_brief) > 120:
                            args_brief = args_brief[:120] + "..."
                        parts.append(f"- {tc.name}({args_brief})")
                elif msg.role == "assistant" and msg.content:
                    text = msg.content
                    if len(text) > 200:
                        text = text[:200] + "..."
                    parts.append(f"- Koda: {text}")
        return "硬裁摘要（无 LLM）：\n" + "\n".join(parts) if parts else "(空)"


def summary_marker(text: str) -> str:
    return f"{SUMMARY_MARKER}\n\n{text}"


def _format_message_for_summary(msg: Message) -> str:
    """将单条 Message 格式化为摘要输入的文本。"""
    if msg.role == "system":
        return f"[system] {msg.content or ''}"
    if msg.role == "user":
        return f"[user] {msg.content or ''}"
    if msg.role == "assistant":
        parts: list[str] = []
        if msg.content:
            parts.append(f"[assistant] {msg.content}")
        if msg.tool_calls:
            for tc in msg.tool_calls:
                args_str = json.dumps(tc.args, ensure_ascii=False)
                parts.append(f"[tool_call] {tc.name}({args_str})")
        return "\n".join(parts) if parts else "[assistant] (empty)"
    if msg.role == "tool_result":
        parts = []
        for tr in (msg.tool_results or []):
            content = tr.content
            if len(content) > 500:
                content = content[:500] + f"... (truncated, full length: {len(tr.content)})"
            parts.append(f"[tool_result] {content}")
        return "\n".join(parts)
    return f"[{msg.role}] {msg.content or ''}"
