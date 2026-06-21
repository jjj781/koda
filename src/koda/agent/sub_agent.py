"""子 Agent——独立的 AgentLoop 实例，用于并行工作。

子 Agent 与主 Agent 共享 provider，但拥有独立的 message history。
默认使用过滤后的工具子集（排除 spawn_agent 自身以防递归）。
"""
from koda.agent.loop import AgentLoop
from koda.tools.base import ToolRegistry


def _make_sub_tools(parent_tools: ToolRegistry, allowed: list[str] | None) -> ToolRegistry:
    """从父 ToolRegistry 构建子 Agent 可用的工具子集。

    - allowed=None：继承父工具，但排除 'spawn_agent'（防子→孙递归）。
    - allowed=['read_file','search']：仅保留白名单中的工具（同样排除 spawn_agent）。
    """
    sub = ToolRegistry()
    for tool in parent_tools._tools.values():
        if tool.name == "spawn_agent":
            continue
        if allowed is None or tool.name in allowed:
            sub.register(tool)
    return sub


async def run_sub_agent(
    task: str,
    provider,
    tools,
    renderer,
    allowed_tools: list[str] | None = None,
) -> str:
    """创建独立的 Agent 循环并运行到完成。

    - tools：父 ToolRegistry，内部按 allowed_tools 过滤为子集。
    - renderer：建议传静默 renderer（如 SilentRenderer），避免与主 Agent 输出交错。
    """
    sub_tools = _make_sub_tools(tools, allowed_tools)
    sub_loop = AgentLoop(provider=provider, tools=sub_tools, renderer=renderer)
    return await sub_loop.run(task)
