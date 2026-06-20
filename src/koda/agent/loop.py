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
            response = await self._get_response(schemas)
            self.messages.append(response)

            if not response.tool_calls:
                return response.content or "（无响应）"

            tool_results = []
            for tc in response.tool_calls:
                tool_results.append(await self._execute_tool(tc))

            self.messages.append(Message(role="tool_result", tool_results=tool_results))

    async def _get_response(self, schemas):
        """获取 LLM 响应，优先使用流式输出（Rich Live Markdown 实时渲染）。"""
        if hasattr(self.provider, 'chat_stream') and self.renderer:
            with self.renderer.stream_live() as add_token:
                return await self.provider.chat_stream(self.messages, schemas, on_text=add_token)
        return await self.provider.chat(self.messages, schemas)

    async def _execute_tool(self, tc):
        """执行单个工具调用，含 UI 反馈和错误边界。"""
        if self.renderer:
            self.renderer.render_tool_call(tc.name, tc.args)
        try:
            tool = self.tools.route(tc.name)
            if self.renderer:
                with self.renderer.tool_spinner(f"{tc.name} 执行中..."):
                    result_text = await tool.execute(**tc.args)
            else:
                result_text = await tool.execute(**tc.args)
        except Exception as e:
            result_text = f"错误: {e}"
        is_error = "错误" in result_text or "Error" in result_text
        if self.renderer:
            self.renderer.render_tool_result(result_text, is_error=is_error)
        return ToolResult(tool_call_id=tc.id, content=result_text, is_error=is_error)
