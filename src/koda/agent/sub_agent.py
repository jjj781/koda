"""子 Agent——独立的 AgentLoop 实例，用于并行工作。

子 Agent 与主 Agent 共享 provider，但拥有独立的 message history。
默认使用过滤后的工具子集（排除 spawn_agent 自身以防递归）。
"""
from koda.agent.loop import AgentLoop
from koda.permissions.engine import PermissionMode
from koda.tools.base import ToolRegistry


_READ_ONLY_TOOLS = {"read_file", "write_file", "search", "read_skill"}


def _is_readonly_tool(tool, judge=None) -> bool:
    """判定工具是否为只读：judge 回调（MCP readonly）优先，否则回退到内置名单。"""
    if judge is not None and judge(tool.name):
        return True
    return tool.name in _READ_ONLY_TOOLS


def _make_sub_tools(
    parent_tools: ToolRegistry,
    allowed: list[str] | None,
    permission_mode: PermissionMode,
    readonly_judge=None,
) -> ToolRegistry:
    """从父 ToolRegistry 构建子 Agent 可用的工具子集。

    - allowed=None 且 accept-edits：仅保留只读工具（含 readonly MCP 工具）。
    - allowed=None 且其他模式：继承父工具，但排除 'spawn_agent'（防子→孙递归）。
    - allowed=[...]：仅保留白名单中的工具（同样排除 spawn_agent）。
    """
    sub = ToolRegistry()
    if allowed is None and permission_mode == PermissionMode.ACCEPT_EDITS:
        for tool in parent_tools._tools.values():
            if tool.name == "spawn_agent":
                continue
            if _is_readonly_tool(tool, readonly_judge):
                sub.register(tool)
        return sub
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
    permission_engine=None,
    readonly_judge=None,
    skill_index_text: str = "",
) -> str:
    """创建独立的 Agent 循环并运行到完成。

    - tools：父 ToolRegistry，内部按 allowed_tools 过滤为子集。
    - renderer：建议传 None（静默），避免与主 Agent 输出交错。
    - permission_engine：父引擎的副本，继承模式/沙箱/黑名单。
    - skill_index_text：skill 清单文本，传给子 Agent 的 composer。
    """
    from koda.prompts.loader import load_default_prompts

    mode = permission_engine.mode if permission_engine else PermissionMode.ACCEPT_EDITS
    sub_tools = _make_sub_tools(tools, allowed_tools, mode, readonly_judge=readonly_judge)
    sub_engine = permission_engine.copy() if permission_engine else None
    sub_composer = load_default_prompts(skill_index_text=skill_index_text)
    sub_loop = AgentLoop(
        provider=provider,
        tools=sub_tools,
        renderer=renderer,
        permission_engine=sub_engine,
        prompt_composer=sub_composer,
    )
    return await sub_loop.run(task)
