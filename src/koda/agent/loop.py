"""Agent 循环——反复调用 LLM 直到返回纯文本。"""
import asyncio
from koda.llm.types import Message, ToolResult
from koda.prompts.composer import PromptComposer, SessionContext
from koda.prompts.loader import load_default_prompts


class AgentLoop:
    MAX_MESSAGES = 100
    MAX_RETRIES = 3
    BASE_DELAY = 1.0

    def __init__(self, provider, tools, renderer, prompt_composer: PromptComposer | None = None):
        self.provider = provider
        self.tools = tools
        self.renderer = renderer
        self.prompt_composer = prompt_composer or load_default_prompts()
        self.messages: list[Message] = []

    async def run(self, user_input: str, explicit_task: str | None = None) -> str:
        system_msg = self.prompt_composer.compose(
            SessionContext(
                tools=self.tools.get_schemas() if self.tools else [],
                user_input=user_input,
                explicit_task=explicit_task,
            )
        )
        self.messages = self._ensure_system_message(self.messages, system_msg)
        self.messages.append(Message(role="user", content=user_input))
        self._truncate_history()
        while True:
            schemas = self.tools.get_schemas() if self.tools else []
            response = await self._chat_with_retry(schemas)
            if response is None:
                return "错误：LLM 多次调用失败，请检查网络连接或 API key。"
            self.messages.append(response)

            if not response.tool_calls:
                return response.content or "（无响应）"

            tool_results = []
            for tc in response.tool_calls:
                tool_results.append(await self._execute_tool(tc))

            self.messages.append(Message(role="tool_result", tool_results=tool_results))
            self._truncate_history()

    @staticmethod
    def _ensure_system_message(messages: list[Message], system_msg: Message) -> list[Message]:
        """确保消息列表第一个为 system message；若已有则替换内容。"""
        if messages and messages[0].role == "system":
            return [system_msg] + messages[1:]
        return [system_msg] + messages

    async def _chat_with_retry(self, schemas: list[dict]) -> Message | None:
        """调用 _get_response()，失败时指数退避重试。"""
        for attempt in range(self.MAX_RETRIES):
            try:
                return await self._get_response(schemas)
            except Exception as e:
                if attempt < self.MAX_RETRIES - 1:
                    delay = self.BASE_DELAY * (2 ** attempt)
                    if self.renderer:
                        self.renderer.render_status(f"LLM 错误: {e}。{delay}s 后重试...")
                    await asyncio.sleep(delay)
                else:
                    if self.renderer:
                        self.renderer.render_status(f"LLM 错误，已重试 {self.MAX_RETRIES} 次: {e}")
        return None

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
            result_text = await tool.execute(**tc.args)
        except Exception as e:
            result_text = f"错误: {e}"
        is_error = "错误" in result_text or "Error" in result_text
        if self.renderer:
            self.renderer.render_tool_result(result_text, is_error=is_error)
        return ToolResult(tool_call_id=tc.id, content=result_text, is_error=is_error)

    def _truncate_history(self) -> None:
        """仅保留最近的消息，确保不超出上下文窗口。

        保证不拆散 tool_use / tool_result 配对：
        Anthropic API 要求 assistant 的 tool_use 块和紧随其后的
        user(tool_result) 块必须成对出现，截断点必须跳过整组。
        """
        if len(self.messages) <= self.MAX_MESSAGES:
            return
        head = self.messages[:1] if self.messages[0].role == "system" else []
        keep = self.MAX_MESSAGES - len(head)
        tail = self.messages[-keep:]
        while tail and tail[0].role == "tool_result":
            idx = len(self.messages) - keep - 1
            if idx < len(head):
                break
            prev = self.messages[idx]
            if prev.role == "assistant" and prev.tool_calls:
                keep += 1
                tail = self.messages[-keep:]
            else:
                break
        self.messages = head + tail
