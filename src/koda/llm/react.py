"""ReAct 模式适配器，给不支持原生 tool calling 的模型用。

注入 system prompt，教模型用以下格式输出工具调用：
<tool_call>{"name": "...", "args": {...}}</tool_call>
"""
import json
import re
from koda.llm.base import AbstractProvider
from koda.llm.types import Message, ToolCall

REACT_SYSTEM_PROMPT = """\
你可以使用工具。要调用工具，请严格按以下格式输出：

<tool_call>
{"name": "工具名", "args": {"参数1": "值1"}}
</tool_call>

工具执行结果会返回给你。继续直到任务完成。

可用工具及其参数 schema："""


class ReActProvider(AbstractProvider):
    """包装任何无原生 tool calling 的 provider，加入 ReAct 提示。"""

    def __init__(self, inner_provider: AbstractProvider):
        self._inner = inner_provider
        self.context_window = inner_provider.context_window

    async def chat(self, messages: list[Message], tools: list[dict]) -> Message:
        if not tools:
            return await self._inner.chat(messages, tools=[])

        system_msg = REACT_SYSTEM_PROMPT
        tool_descs = "\n\n".join(
            f"- {t['name']}: {t['description']}\n  参数 schema: {json.dumps(t['input_schema'], ensure_ascii=False)}"
            for t in tools
        )
        system_msg += f"\n\n{tool_descs}"

        augmented = [Message(role="system", content=system_msg)] + messages
        response = await self._inner.chat(augmented, tools=[])

        text = response.content or ""
        tool_calls = _parse_tool_calls(text)

        if tool_calls:
            clean_text = _remove_tool_call_blocks(text)
            return Message(role="assistant", content=clean_text.strip() or None, tool_calls=tool_calls)
        return response


def _parse_tool_calls(text: str) -> list[ToolCall]:
    pattern = r"<tool_call>\s*(.*?)\s*</tool_call>"
    matches = re.findall(pattern, text, re.DOTALL)
    result = []
    for i, m in enumerate(matches):
        try:
            data = json.loads(m)
        except json.JSONDecodeError:
            continue
        if not isinstance(data, dict):
            continue
        name = data.get("name")
        if not isinstance(name, str):
            continue
        args = data.get("args", {})
        if not isinstance(args, dict):
            args = {}
        result.append(ToolCall(
            id=f"react_{i}",
            name=name,
            args=args,
        ))
    return result


def _remove_tool_call_blocks(text: str) -> str:
    return re.sub(r"<tool_call>.*?</tool_call>", "", text, flags=re.DOTALL)
