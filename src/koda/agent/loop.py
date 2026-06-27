"""Agent 循环——反复调用 LLM 直到返回纯文本。"""
import asyncio
import re
from koda.agent.compactor import Compactor
from koda.llm.types import Message, ToolResult
from koda.permissions.engine import PermissionMode
from koda.prompts.composer import PromptComposer, SessionContext
from koda.prompts.loader import load_default_prompts


class AgentLoop:
    MAX_MESSAGES = 100
    MAX_RETRIES = 3
    BASE_DELAY = 1.0

    def __init__(self, provider, tools, renderer, prompt_composer: PromptComposer | None = None, permission_engine=None, compactor: Compactor | None = None):
        self.provider = provider
        self.tools = tools
        self.renderer = renderer
        self.prompt_composer = prompt_composer or load_default_prompts()
        self.permission_engine = permission_engine
        self.compactor = compactor
        self.messages: list[Message] = []

    async def run(self, user_input: str) -> str:
        system_msg = self._compose_system_msg(user_input)
        self.messages = self._ensure_system_message(self.messages, system_msg)
        self.messages.append(Message(role="user", content=user_input))
        schemas = self.tools.get_schemas() if self.tools else []
        await self._maybe_compact(schemas)
        self._truncate_history()
        while True:
            response = await self._chat_with_retry(schemas)
            if response is None:
                return "错误：LLM 多次调用失败，请检查网络连接或 API key。"
            self.messages.append(response)

            if self._in_plan_mode_awaiting_plan():
                if response.tool_calls:
                    self.messages.append(Message(role="tool_result", tool_results=[
                        ToolResult(tool_call_id="plan", content="Plan mode 下请先输出 Plan，不要调用工具。", is_error=True)
                    ]))
                    continue
                plan_steps = self._parse_plan(response.content or "")
                if not plan_steps:
                    self.messages.append(Message(role="tool_result", tool_results=[
                        ToolResult(tool_call_id="plan", content="未能从回复中解析出 Plan 步骤。请使用类似 '[read_file] src/foo.py — 说明' 的格式输出。", is_error=True)
                    ]))
                    continue
                approved = await self._request_plan_approval(response.content or "")
                if not approved:
                    #　拒绝批准后必须退出 PLAN 模式，否则 waiting_for_plan() 持续为 True，
                    #　下一轮 REPL 会因 _in_plan_mode_awaiting_plan() 把 routing_input 强制锁为 "/plan"，
                    #　导致后续任何输入都路由到 PLAN_PROMPT，提示词永远停留在 plan。
                    self.permission_engine.switch_mode(PermissionMode.ACCEPT_EDITS)
                    self._switch_to_execution_prompt()
                    return "Plan 未获批准，操作已取消。"
                self.permission_engine.set_plan(plan_steps)
                self._switch_to_execution_prompt()
                self.messages.append(Message(role="user", content="Plan 已批准，请按 Plan 执行。"))
                await self._maybe_compact(schemas)
                self._truncate_history()
                continue

            if not response.tool_calls:
                if self._in_plan_mode_with_plan():
                    self._finish_plan()
                return response.content or "（无响应）"

            tool_results = []
            for tc in response.tool_calls:
                tool_results.append(await self._execute_tool(tc))

            self.messages.append(Message(role="tool_result", tool_results=tool_results))
            await self._maybe_compact(schemas)
            self._truncate_history()

    async def _maybe_compact(self, schemas: list[dict]) -> None:
        """调用 Compactor 压缩历史（如果已注入）。"""
        if self.compactor is not None:
            await self.compactor.maybe_compress(self.messages, schemas)

    def _compose_system_msg(self, user_input: str) -> Message:
        # Plan mode 等待 Plan 时，用能命中 plan task prompt 的输入进行路由
        routing_input = "/plan" if self._in_plan_mode_awaiting_plan() else user_input
        return self.prompt_composer.compose(
            SessionContext(
                tools=self.tools.get_schemas() if self.tools else [],
                user_input=routing_input,
            )
        )

    def _in_plan_mode_awaiting_plan(self) -> bool:
        return (
            self.permission_engine is not None
            and self.permission_engine.mode == PermissionMode.PLAN
            and self.permission_engine.waiting_for_plan()
        )

    def _in_plan_mode_with_plan(self) -> bool:
        return (
            self.permission_engine is not None
            and self.permission_engine.mode == PermissionMode.PLAN
            and not self.permission_engine.waiting_for_plan()
        )

    def _finish_plan(self) -> None:
        self.permission_engine.switch_mode(PermissionMode.ACCEPT_EDITS)
        self.permission_engine.clear_plan()
        system_msg = self._compose_system_msg("")
        self.messages = self._ensure_system_message(self.messages, system_msg)

    def _switch_to_execution_prompt(self) -> None:
        """Plan 批准后，把系统提示词从 plan 切回默认任务提示词。"""
        system_msg = self._compose_system_msg("")
        self.messages = self._ensure_system_message(self.messages, system_msg)

    async def _request_plan_approval(self, plan_text: str) -> bool:
        prompt = f"\nKoda 提出以下 Plan：\n\n{plan_text}\n\n是否批准并执行？[y/N]"
        return (await asyncio.to_thread(input, prompt)).strip().lower() in ("y", "yes")

    @staticmethod
    def _parse_plan(text: str) -> list[tuple[str, str]]:
        pattern = re.compile(
            r"^\s*(?:\d+\.|[\-\*])\s*\[(\w+)\]\s+(.+?)(?:\s*[—\-]\s*(.*))?$",
            re.MULTILINE,
        )
        return [(tool.strip(), target.strip()) for tool, target, _ in pattern.findall(text)]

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
        """执行单个工具调用，含权限检查、UI 反馈和错误边界。"""
        if self.renderer:
            self.renderer.render_tool_call(tc.name, tc.args)

        if self.permission_engine:
            allowed, reason = await self.permission_engine.authorize(tc.name, tc.args)
            if not allowed:
                result_text = f"权限检查失败: {reason}"
                if self.renderer:
                    self.renderer.render_tool_result(result_text, is_error=True)
                return ToolResult(tool_call_id=tc.id, content=result_text, is_error=True)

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
