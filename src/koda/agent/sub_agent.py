"""子 Agent——独立的 AgentLoop 实例，用于并行工作。

子 Agent 与主 Agent 共享 provider，但拥有独立的 message history。
默认使用过滤后的工具子集（排除 spawn_agent 自身以防递归）。
支持通过 role_name 查找 AgentProfile 注入角色系统提示词前缀和工具约束。
"""
from pathlib import Path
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
    cwd: str | None = None,
) -> ToolRegistry:
    """从父 ToolRegistry 构建子 Agent 可用的工具子集。

    - allowed=None 且 accept-edits：仅保留只读工具（含 readonly MCP 工具）。
    - allowed=None 且其他模式：继承父工具，但排除 'spawn_agent'（防子→孙递归）。
    - allowed=[...]：仅保留白名单中的工具（同样排除 spawn_agent）。
    - cwd 非空时：为 read_file / write_file / execute 构造绑 cwd 的新实例。
    """
    from koda.tools.read_file import ReadFileTool
    from koda.tools.write_file import WriteFileTool
    from koda.tools.execute import ExecuteTool

    sub = ToolRegistry()
    bound_cwd = Path(cwd) if cwd else None

    if allowed is None and permission_mode == PermissionMode.ACCEPT_EDITS:
        for tool in parent_tools._tools.values():
            if tool.name == "spawn_agent":
                continue
            if _is_readonly_tool(tool, readonly_judge):
                if bound_cwd and tool.name in ("read_file", "write_file", "execute"):
                    sub.register(_bind_cwd_tool(tool, bound_cwd))
                else:
                    sub.register(tool)
        return sub

    for tool in parent_tools._tools.values():
        if tool.name == "spawn_agent":
            continue
        if allowed is None or tool.name in allowed:
            if bound_cwd and tool.name in ("read_file", "write_file", "execute"):
                sub.register(_bind_cwd_tool(tool, bound_cwd))
            else:
                sub.register(tool)
    return sub


def _bind_cwd_tool(original, cwd_path: Path):
    """为文件类工具构造绑定了指定 cwd 的新实例。"""
    from koda.tools.read_file import ReadFileTool
    from koda.tools.write_file import WriteFileTool
    from koda.tools.execute import ExecuteTool

    provider = lambda: cwd_path  # noqa: E731
    if original.name == "read_file":
        return ReadFileTool(cwd_provider=provider)
    if original.name == "write_file":
        return WriteFileTool(cwd_provider=provider)
    if original.name == "execute":
        return ExecuteTool(cwd_provider=provider)
    return original


def _resolve_role(agent_registry, role_name: str | None):
    """从 registry 查找角色 profile；返回 profile 或 None。"""
    if agent_registry is None or not role_name:
        return None
    return agent_registry.get(role_name)


async def run_sub_agent(
    task: str,
    provider,
    tools,
    renderer,
    allowed_tools: list[str] | None = None,
    permission_engine=None,
    readonly_judge=None,
    skill_index_text: str = "",
    cwd: str | None = None,
    agent_registry=None,
    role_name: str | None = None,
) -> str:
    """创建独立的 Agent 循环并运行到完成。

    - tools：父 ToolRegistry，内部按 allowed_tools 过滤为子集。
    - renderer：建议传 None（静默），避免与主 Agent 输出交错。
    - permission_engine：父引擎的副本，继承模式/沙箱/黑名单。
    - skill_index_text：skill 清单文本，传给子 Agent 的 composer。
    - cwd：可选，子 Agent 的工作目录；非空时文件类工具绑定此 cwd。
    - agent_registry：可选，AgentRegistry 实例，用于查找 role profile。
    - role_name：可选，指派的角色名；非空时从 registry 查 profile 注入。
    """
    from koda.prompts.loader import load_default_prompts

    # 解析角色 profile
    profile = _resolve_role(agent_registry, role_name)

    # 角色模式覆盖
    mode = permission_engine.mode if permission_engine else PermissionMode.ACCEPT_EDITS
    if profile and profile.mode == "readonly":
        mode = PermissionMode.ACCEPT_EDITS  # 强制只读

    # 角色工具约束：allowed_tools 取交集（角色优先）
    effective_allowed = allowed_tools
    if profile and profile.allowed_tools:
        if allowed_tools is not None:
            # 取交集：父指定的白名单 ∩ 角色允许的工具
            effective_allowed = [t for t in allowed_tools if t in profile.allowed_tools]
        else:
            effective_allowed = list(profile.allowed_tools)

    sub_tools = _make_sub_tools(
        tools, effective_allowed, mode, readonly_judge=readonly_judge, cwd=cwd,
    )
    sub_engine = permission_engine.copy() if permission_engine else None
    sub_composer = load_default_prompts(
        skill_index_text=skill_index_text,
        agent_index_text="",  # 子 agent 不注入角色清单（避免循环派发）
        system_prefix=profile.system_prefix if profile else "",
    )
    sub_loop = AgentLoop(
        provider=provider,
        tools=sub_tools,
        renderer=renderer,
        permission_engine=sub_engine,
        prompt_composer=sub_composer,
    )
    return await sub_loop.run(task)
