"""子 Agent 生成工具——为独立/并行子任务创建独立的 Agent 循环。

子 Agent 默认继承父工具但排除 spawn_agent 自身（防递归）。
并行执行时各子 Agent 静默运行（renderer=None），结果汇总后由主 Agent 渲染。
"""
import asyncio
from koda.tools.base import Tool


class SpawnAgentTool(Tool):
    name = "spawn_agent"
    description = (
        "生成子 Agent 独立完成任务。"
        "传入 'task' 执行单个子任务，传入 'tasks' 列表则并行执行多个子任务。"
        "每个子 Agent 拥有独立上下文，默认不可再生成子 Agent。"
        "返回各子 Agent 的执行结果。"
    )
    parameters = {
        "type": "object",
        "properties": {
            "task": {"type": "string", "description": "单个子 Agent 的任务描述"},
            "tasks": {
                "type": "array",
                "items": {"type": "string"},
                "description": "多个并行执行的任务列表",
            },
        },
        "required": [],
    }

    def __init__(self, provider, tools, permission_engine=None, readonly_judge=None,
                 skill_index_text: str = ""):
        self._provider = provider
        self._tools = tools
        self._permission_engine = permission_engine
        self._readonly_judge = readonly_judge
        self._skill_index_text = skill_index_text

    async def execute(self, task: str = "", tasks: list[str] | None = None) -> str:
        from koda.agent.sub_agent import run_sub_agent

        task_list = tasks if tasks else [task] if task else []
        if not task_list:
            return "错误：请提供 'task' 或 'tasks' 参数。"

        if len(task_list) == 1:
            return await run_sub_agent(
                task_list[0], self._provider, self._tools,
                renderer=None, allowed_tools=None,
                permission_engine=self._permission_engine,
                readonly_judge=self._readonly_judge,
                skill_index_text=self._skill_index_text,
            )

        # 并行执行：各子 Agent 静默运行，避免输出交错。
        coros = [
            run_sub_agent(t, self._provider, self._tools,
                          renderer=None, allowed_tools=None,
                          permission_engine=self._permission_engine,
                          readonly_judge=self._readonly_judge,
                          skill_index_text=self._skill_index_text)
            for t in task_list
        ]
        results = await asyncio.gather(*coros, return_exceptions=True)

        output_parts = []
        for i, r in enumerate(results):
            if isinstance(r, Exception):
                output_parts.append(f"[子 Agent {i+1} 错误] {r}")
            else:
                output_parts.append(f"[子 Agent {i+1}] {r}")
        return "\n\n".join(output_parts)
