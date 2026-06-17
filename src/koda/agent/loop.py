"""Agent 循环——反复调用 LLM 直到返回纯文本。"""
from koda.llm.types import Message


class AgentLoop:
    def __init__(self, provider, tools, renderer):
        self.provider = provider
        self.tools = tools
        self.renderer = renderer

    async def run(self, user_input: str) -> str:
        messages = [Message(role="user", content=user_input)]
        response = await self.provider.chat(messages, self.tools)
        return response.content or "（无响应）"
