"""子 Agent 生成工具——为独立/并行子任务创建独立的 Agent 循环。

子 Agent 默认继承父工具但排除 spawn_agent 自身（防递归）。
可选 allowed_tools 白名单进一步收窄子 Agent 可用工具。
"""
import asyncio
from koda.tools.base import Tool


class SpawnAgentTool(Tool):
    name = "spawn_agent"
    description = (
        "生成子 Agent 独立完成一项任务，用于可并行的独立子任务。"
        "子 Agent 拥有独立上下文，默认不可再生成子 Agent（防递归）。"
        "返回执行结果字符串。"
    )
    parameters = {
        "type": "object",
        "properties": {
            "task": {"type": "string", "description": "单个子 Agent 的任务描述"},
        },
        "required": ["task"],
    }

    def __init__(self, provider, tools, renderer):
        self._provider = provider
        self._tools = tools
        self._renderer = renderer

    async def execute(self, task: str) -> str:
        from koda.agent.sub_agent import run_sub_agent
        result = await run_sub_agent(
            task=task,
            provider=self._provider,
            tools=self._tools,
            renderer=None,  # 子 Agent 静默执行，结果由主 Agent 渲染
            allowed_tools=None,
        )
        return result
