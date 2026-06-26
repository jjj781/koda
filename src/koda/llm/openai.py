"""OpenAI provider 适配器。"""
import json
from openai import AsyncOpenAI
from koda.llm.base import AbstractProvider, DEFAULT_CONTEXT_WINDOW
from koda.llm.types import Message, ToolCall

_OPENAI_CONTEXT_WINDOWS: dict[str, int] = {
    "gpt-4o": 128_000,
    "gpt-4o-mini": 128_000,
    "gpt-4-turbo": 128_000,
    "gpt-4-turbo-preview": 128_000,
    "gpt-4": 8_192,
    "gpt-3.5-turbo": 16_385,
    "o1": 200_000,
    "o1-mini": 128_000,
    "o1-pro": 200_000,
    "o3": 200_000,
    "o3-mini": 200_000,
}


def _to_openai_messages(messages: list[Message]) -> list[dict]:
    result = []
    for m in messages:
        if m.role == "system":
            result.append({"role": "system", "content": m.content or ""})
        elif m.role == "tool_result":
            for tr in (m.tool_results or []):
                result.append({
                    "role": "tool",
                    "tool_call_id": tr.tool_call_id,
                    "content": tr.content,
                })
        elif m.role == "assistant" and m.tool_calls:
            result.append({
                "role": "assistant",
                "content": m.content or "",
                "tool_calls": [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {"name": tc.name, "arguments": json.dumps(tc.args)},
                    }
                    for tc in m.tool_calls
                ],
            })
        else:
            result.append({"role": m.role, "content": m.content or ""})
    return result


def _to_openai_tools(tools: list[dict]) -> list[dict]:
    return [
        {
            "type": "function",
            "function": {
                "name": t["name"],
                "description": t["description"],
                "parameters": t["input_schema"],
            },
        }
        for t in tools
    ]


def _from_openai_response(response) -> Message:
    choice = response.choices[0]
    msg = choice.message
    tool_calls = None
    if msg.tool_calls:
        parsed = []
        for tc in msg.tool_calls:
            try:
                args = json.loads(tc.function.arguments)
            except json.JSONDecodeError:
                args = {}
            parsed.append(ToolCall(id=tc.id, name=tc.function.name, args=args))
        tool_calls = parsed
    return Message(role="assistant", content=msg.content if msg.content else None, tool_calls=tool_calls)


class OpenAIProvider(AbstractProvider):
    def __init__(self, api_key: str, base_url: str = "", model: str = "gpt-4o"):
        self.api_key = api_key
        self.model = model
        self.context_window = _OPENAI_CONTEXT_WINDOWS.get(model, DEFAULT_CONTEXT_WINDOW)
        kwargs = {"api_key": api_key}
        if base_url:
            kwargs["base_url"] = base_url
        self._client = AsyncOpenAI(**kwargs)

    async def chat(self, messages: list[Message], tools: list[dict]) -> Message:
        kwargs = {
            "model": self.model,
            "messages": _to_openai_messages(messages),
        }
        if tools:
            kwargs["tools"] = _to_openai_tools(tools)

        response = await self._client.chat.completions.create(**kwargs)
        return _from_openai_response(response)

    async def chat_stream(self, messages: list[Message], tools: list[dict], on_text=None) -> Message:
        """流式 chat。每收到 text token 调用 on_text(token)，返回完整 Message。

        处理 OpenAI 流式 delta：
        - delta.content → 调用 on_text 回调
        - delta.tool_calls → 按 index 累积 id、function.name、function.arguments
        """
        kwargs = {
            "model": self.model,
            "messages": _to_openai_messages(messages),
            "stream": True,
        }
        if tools:
            kwargs["tools"] = _to_openai_tools(tools)

        text_parts = []
        tool_calls_by_index = {}  # index → {id, name, arguments}

        response = await self._client.chat.completions.create(**kwargs)
        async for chunk in response:
            if not chunk.choices:
                continue
            delta = chunk.choices[0].delta
            if delta.content:
                text_parts.append(delta.content)
                if on_text:
                    on_text(delta.content)
            if delta.tool_calls:
                for tc in delta.tool_calls:
                    idx = tc.index
                    if idx not in tool_calls_by_index:
                        tool_calls_by_index[idx] = {"id": "", "name": "", "arguments": ""}
                    entry = tool_calls_by_index[idx]
                    if tc.id:
                        entry["id"] = tc.id
                    if tc.function:
                        if tc.function.name:
                            entry["name"] = tc.function.name
                        if tc.function.arguments:
                            entry["arguments"] += tc.function.arguments

        tool_calls = []
        for entry in tool_calls_by_index.values():
            try:
                args = json.loads(entry["arguments"])
            except json.JSONDecodeError:
                args = {}
            tool_calls.append(ToolCall(id=entry["id"], name=entry["name"], args=args))

        text = "".join(text_parts) or None
        return Message(role="assistant", content=text, tool_calls=tool_calls or None)
