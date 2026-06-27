"""子 Agent 生成工具——为独立/并行子任务创建独立的 Agent 循环。

子 Agent 默认继承父工具但排除 spawn_agent 自身（防递归）。
并行执行时各子 Agent 静默运行（renderer=None），结果汇总后由主 Agent 渲染。
支持 @role: 前缀指派角色给子 Agent。
"""
import asyncio
import logging
from koda.tools.base import Tool

logger = logging.getLogger(__name__)


def _parse_role(task: str, known_roles: set[str]) -> tuple[str | None, str, str | None]:
    """解析 task 中的 @role: 前缀。

    返回 (role_name, cleaned_task, warning)。
    - role_name：解析到的角色名（未知角色也返回名字）。
    - cleaned_task：剥离 @role: 前缀后的任务描述。
    - warning：未知角色时的警告文本，已知角色时为 None。
    """
    if not task.startswith("@"):
        return None, task, None

    # @ 后紧接空格不算 role（如 "@ code-reviewer: ..."）
    if len(task) < 2 or task[1] == " ":
        return None, task, None

    colon_idx = task.find(":")
    if colon_idx < 2:  # 没有冒号或冒号紧跟 @（如 "@:"）
        return None, task, None

    role_name = task[1:colon_idx].strip()
    if not role_name:
        return None, task, None

    cleaned = task[colon_idx + 1:].lstrip()
    if role_name not in known_roles:
        return role_name, cleaned, f"[警告：未知角色 '{role_name}'，以默认方式执行]"
    return role_name, cleaned, None


class SpawnAgentTool(Tool):
    name = "spawn_agent"
    description = (
        "生成子 Agent 独立完成任务。"
        "传入 'task' 执行单个子任务，传入 'tasks' 列表则并行执行多个子任务。"
        "每个子 Agent 拥有独立上下文，默认不可再生成子 Agent。"
        "支持在 task 中使用 @<role>: 前缀指派角色（例如 @researcher: 调研 X）。"
        "返回各子 Agent 的执行结果。"
    )
    parameters = {
        "type": "object",
        "properties": {
            "task": {
                "type": "string",
                "description": "单个子 Agent 的任务描述。可用 @<role>: 前缀指派角色。",
            },
            "tasks": {
                "type": "array",
                "items": {"type": "string"},
                "description": "多个并行执行的任务列表。每个可用 @<role>: 前缀指派角色。",
            },
            "allowed_tools": {
                "type": "array",
                "items": {"type": "string"},
                "description": "子 Agent 可使用的工具白名单，默认继承父工具子集。",
            },
            "cwd": {
                "type": "string",
                "description": "单 task 时可选，子 Agent 的工作目录（绝对路径）。"
            },
            "cwds": {
                "type": "array",
                "items": {"type": "string"},
                "description": "配 tasks 列表时可选，各子 Agent 的工作目录列表，长度需与 tasks 对齐。"
            },
        },
        "required": [],
    }

    def __init__(self, provider, tools, permission_engine=None, readonly_judge=None,
                 skill_index_text: str = "", agent_registry=None):
        self._provider = provider
        self._tools = tools
        self._permission_engine = permission_engine
        self._readonly_judge = readonly_judge
        self._skill_index_text = skill_index_text
        self._agent_registry = agent_registry

    async def execute(self, task: str = "", tasks: list[str] | None = None,
                      allowed_tools: list[str] | None = None,
                      cwd: str | None = None, cwds: list[str] | None = None) -> str:
        from koda.agent.sub_agent import run_sub_agent

        task_list = tasks if tasks else [task] if task else []
        if not task_list:
            return "错误：请提供 'task' 或 'tasks' 参数。"

        # cwds 长度校验
        if cwds is not None and tasks is not None:
            if len(cwds) != len(tasks):
                return f"错误：cwds 长度（{len(cwds)}）与 tasks 长度（{len(tasks)}）不一致。"

        # 准备角色信息
        known_roles: set[str] = set()
        if self._agent_registry is not None:
            known_roles = set(self._agent_registry.names)

        # 解析所有 task 的 @role 前缀
        resolved = [_parse_role(t, known_roles) for t in task_list]
        roles = [r[0] for r in resolved]
        cleaned_tasks = [r[1] for r in resolved]
        warnings = [r[2] for r in resolved]

        if len(task_list) == 1:
            effective_cwd = cwd or (cwds[0] if cwds else None)
            if warnings[0]:
                logger.warning(warnings[0])
            result = await run_sub_agent(
                cleaned_tasks[0], self._provider, self._tools,
                renderer=None, allowed_tools=allowed_tools,
                permission_engine=self._permission_engine,
                readonly_judge=self._readonly_judge,
                skill_index_text=self._skill_index_text,
                cwd=effective_cwd,
                agent_registry=self._agent_registry,
                role_name=roles[0],
            )
            if warnings[0]:
                return f"{warnings[0]}\n\n{result}"
            return result

        # 并行执行
        coros = [
            _run_one(
                cleaned_tasks[i], self._provider, self._tools,
                self._permission_engine, self._readonly_judge,
                self._skill_index_text,
                allowed_tools=allowed_tools,
                cwd=cwds[i] if cwds else None,
                agent_registry=self._agent_registry,
                role_name=roles[i],
                warning=warnings[i],
            )
            for i in range(len(task_list))
        ]
        results = await asyncio.gather(*coros, return_exceptions=True)

        output_parts = []
        for i, r in enumerate(results):
            if isinstance(r, Exception):
                output_parts.append(f"[子 Agent {i+1} 错误] {r}")
            else:
                output_parts.append(f"[子 Agent {i+1}] {r}")
        return "\n\n".join(output_parts)


async def _run_one(task, provider, tools, permission_engine, readonly_judge,
                   skill_index_text, allowed_tools=None, cwd=None,
                   agent_registry=None, role_name=None, warning=None):
    """运行单个子 Agent，返回结果文本。"""
    from koda.agent.sub_agent import run_sub_agent

    if warning:
        logger.warning(warning)

    result = await run_sub_agent(
        task, provider, tools,
        renderer=None, allowed_tools=allowed_tools,
        permission_engine=permission_engine,
        readonly_judge=readonly_judge,
        skill_index_text=skill_index_text,
        cwd=cwd,
        agent_registry=agent_registry,
        role_name=role_name,
    )
    if warning:
        return f"{warning}\n\n{result}"
    return result
