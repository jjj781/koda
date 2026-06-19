"""Anthropic Claude provider 适配器。"""
from anthropic import AsyncAnthropic
from koda.llm.base import AbstractProvider
from koda.llm.types import Message, ToolCall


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


class ClaudeProvider(AbstractProvider):
    def __init__(self, api_key: str, base_url: str = "", model: str = "claude-3-5-sonnet-20241022"):
        self.api_key = api_key
        self.model = model
        kwargs = {"api_key": api_key}
        if base_url:
            kwargs["base_url"] = base_url
        self._client = AsyncAnthropic(**kwargs)

    async def chat(self, messages: list[Message], tools: list[dict]) -> Message:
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
                    "content": [{"type": "tool_use", "id": tc.id, "name": tc.name, "input": tc.args}
                                for tc in m.tool_calls],
                })
            else:
                user_assistant_msgs.append({"role": m.role, "content": m.content or ""})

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
