"""基于 tiktoken 的 Token 计数器，用于 Compaction 决策。"""
import json

import tiktoken

from koda.llm.types import Message


class TokenCounter:
    """本地 Token 估算计数器，对所有 provider 统一使用。

    使用 cl100k_base 编码（OpenAI 多数模型的底层 tokenizer），
    对 Claude 模型是近似计数（偏差 5-15%），双水位线留出缓冲。
    """

    def __init__(self, encoding: str = "cl100k_base") -> None:
        self._enc = tiktoken.get_encoding(encoding)

    def count_text(self, text: str) -> int:
        return len(self._enc.encode(text))

    def count_message(self, msg: Message) -> int:
        """单条 Message 的 Token 估算。

        覆盖：content + tool_calls args（dict→json） + tool_results content。
        参考 Anthropic API 计费口径：每条消息按 role 文本 + content blocks + tool_use blocks 计数。
        此处简化为：role + content + tool_calls（name + args json）+ tool_results（content）。
        """
        # Anthropic 对每条消息有固定开销（role 标记等），此处用 4 token 粗估
        total = 4
        if msg.content:
            total += self.count_text(msg.content)
        if msg.tool_calls:
            for tc in msg.tool_calls:
                total += self.count_text(tc.name)
                total += self.count_text(json.dumps(tc.args, ensure_ascii=False))
        if msg.tool_results:
            for tr in msg.tool_results:
                total += self.count_text(tr.content)
        return total

    def count_messages(self, msgs: list[Message]) -> int:
        return sum(self.count_message(m) for m in msgs)

    def count_tools_schema(self, schemas: list[dict]) -> int:
        """tools 定义的 Token 估算。

        schemas 是传给 provider.chat 的工具列表（含 name/description/input_schema）。
        json.dumps 后计数。schemas 形态在同一轮内不变，可按 id(schemas) 缓存。
        """
        if not schemas:
            return 0
        return self.count_text(json.dumps(schemas, ensure_ascii=False))
