"""Agent 循环——反复调用 LLM 直到返回纯文本。"""
from koda.llm.types import Message, ToolResult


class AgentLoop:
    def __init__(self, provider, tools, renderer):
        self.provider = provider
        self.tools = tools
        self.renderer = renderer
        self.messages: list[Message] = []

    async def run(self, user_input: str) -> str:
        self.messages.append(Message(role="user", content=user_input))
        while True:
            schemas = self.tools.get_schemas() if self.tools else []
            response = await self.provider.chat(self.messages, schemas)
            self.messages.append(response)

            if not response.tool_calls:
                return response.content or "（无响应）"

            tool_results = []
            for tc in response.tool_calls:
                tool = self.tools.route(tc.name)
                result_text = await tool.execute(**tc.args)
                is_error = "错误" in result_text or "Error" in result_text
                tool_results.append(ToolResult(
                    tool_call_id=tc.id, content=result_text, is_error=is_error
                ))

            self.messages.append(Message(
                role="tool_result",
                tool_results=tool_results,
            ))
