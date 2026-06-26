"""Anthropic Claude provider 适配器。"""
import json
from anthropic import AsyncAnthropic
from koda.llm.base import AbstractProvider, DEFAULT_CONTEXT_WINDOW
from koda.llm.types import Message, ToolCall

_CLAUDE_CONTEXT_WINDOWS: dict[str, int] = {
    "claude-3-5-sonnet-20241022": 200_000,
    "claude-3-5-haiku-20241022": 200_000,
    "claude-3-opus-20240229": 200_000,
    "claude-sonnet-4-20250514": 200_000,
    "claude-opus-4-20250514": 200_000,
    "claude-haiku-4-20250414": 200_000,
}


def _to_anthropic_tool(schema: dict) -> dict:
    return {
        "name": schema["name"],
        "description": schema["description"],
        "input_schema": schema["input_schema"],
    }


def _from_anthropic_content(content_blocks: list) -> tuple[str | None, list[ToolCall]]:
    text_parts = []
    tool_calls = []
    for block in content_blocks:
        if block.type == "text":
            text_parts.append(block.text)
        elif block.type == "tool_use":
            tool_calls.append(ToolCall(
                id=block.id,
                name=block.name,
                args=block.input,
            ))
    return "".join(text_parts) or None, tool_calls


def _build_anthropic_messages(messages: list[Message]) -> tuple[list[str], list[dict]]:
    """将内部 Message 列表转换为 Anthropic API 格式。
    返回 (system_parts, user_assistant_msgs)。"""
    system_parts = []
    user_assistant_msgs = []
    for m in messages:
        if m.role == "system":
            system_parts.append(m.content or "")
        elif m.role == "tool_result":
            user_assistant_msgs.append({
                "role": "user",
                "content": [
                    {"type": "tool_result", "tool_use_id": tr.tool_call_id, "content": tr.content}
                    for tr in (m.tool_results or [])
                ],
            })
        elif m.tool_calls:
            user_assistant_msgs.append({
                "role": "assistant",
                "content": [
                    {"type": "tool_use", "id": tc.id, "name": tc.name, "input": tc.args}
                    for tc in m.tool_calls
                ],
            })
        else:
            user_assistant_msgs.append({"role": m.role, "content": m.content or ""})
    return system_parts, user_assistant_msgs


class ClaudeProvider(AbstractProvider):
    def __init__(self, api_key: str, base_url: str = "", model: str = "claude-3-5-sonnet-20241022"):
        self.api_key = api_key
        self.model = model
        self.context_window = _CLAUDE_CONTEXT_WINDOWS.get(model, DEFAULT_CONTEXT_WINDOW)
        kwargs = {"api_key": api_key}
        if base_url:
            kwargs["base_url"] = base_url
        self._client = AsyncAnthropic(**kwargs)

    async def chat(self, messages: list[Message], tools: list[dict]) -> Message:
        system_parts, user_assistant_msgs = _build_anthropic_messages(messages)

        kwargs = {
            "model": self.model,
            "max_tokens": 4096,
            "messages": user_assistant_msgs,
        }
        if system_parts:
            kwargs["system"] = "\n".join(system_parts)
        if tools:
            kwargs["tools"] = [_to_anthropic_tool(t) for t in tools]

        response = await self._client.messages.create(**kwargs)
        text, tool_calls = _from_anthropic_content(response.content)
        return Message(role="assistant", content=text, tool_calls=tool_calls or None)

    async def chat_stream(self, messages: list[Message], tools: list[dict], on_text=None) -> Message:
        """流式 chat。每收到 text token 调用 on_text(token)，返回完整 Message。

        处理所有 Anthropic 流式事件类型：
        - text_delta → 调用 on_text 回调
        - input_json_delta → 累积 tool_use 参数 JSON
        - content_block_start (tool_use) → 记录 tool_use id 和 name
        """
        system_parts, user_assistant_msgs = _build_anthropic_messages(messages)

        kwargs = {
            "model": self.model,
            "max_tokens": 4096,
            "messages": user_assistant_msgs,
        }
        if system_parts:
            kwargs["system"] = "\n".join(system_parts)
        if tools:
            kwargs["tools"] = [_to_anthropic_tool(t) for t in tools]

        text_parts = []
        tool_uses = {}  # index → {id, name, args_json}

        async with self._client.messages.stream(**kwargs) as stream:
            async for event in stream:
                if event.type == "content_block_start":
                    block = event.content_block
                    if block.type == "tool_use":
                        tool_uses[event.index] = {
                            "id": block.id,
                            "name": block.name,
                            "args_json": "",
                        }
                elif event.type == "content_block_delta":
                    delta = event.delta
                    if delta.type == "text_delta":
                        text_parts.append(delta.text)
                        if on_text:
                            on_text(delta.text)
                    elif delta.type == "input_json_delta":
                        if event.index in tool_uses:
                            tool_uses[event.index]["args_json"] += delta.partial_json

        # 从累积的 JSON 构建 ToolCall 列表
        tool_calls = []
        for td in tool_uses.values():
            try:
                args = json.loads(td["args_json"])
            except json.JSONDecodeError:
                args = {}
            tool_calls.append(ToolCall(id=td["id"], name=td["name"], args=args))

        text = "".join(text_parts) or None
        return Message(role="assistant", content=text, tool_calls=tool_calls or None)
