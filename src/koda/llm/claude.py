"""Anthropic Claude provider 适配器。"""
from anthropic import AsyncAnthropic
from koda.llm.base import AbstractProvider
from koda.llm.types import Message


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
            kwargs["tools"] = tools

        response = await self._client.messages.create(**kwargs)
        text = "".join(
            block.text for block in response.content if block.type == "text"
        )
        return Message(role="assistant", content=text)
