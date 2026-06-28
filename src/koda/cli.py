"""CLI 入口点，argparse 实现。"""
import argparse
import asyncio
import sys
from pathlib import Path

from koda.agent.compactor import Compactor, CompactorConfig
from koda.agent.token_counter import TokenCounter
from koda.config import load_config
from koda.llm.claude import ClaudeProvider
from koda.llm.openai import OpenAIProvider
from koda.llm.react import ReActProvider
from koda.agent.loop import AgentLoop
from koda.mcp import load_mcp_config, MCPRegistry
from koda.permissions import (
    PermissionMode,
    build_engine,
    detect_sandbox_root,
    load_policy,
    merge_policy,
)
from koda.tools.base import ToolRegistry
from koda.tools.read_file import ReadFileTool
from koda.tools.write_file import WriteFileTool
from koda.tools.execute import ExecuteTool
from koda.tools.search import SearchTool
from koda.tools.spawn_agent import SpawnAgentTool
from koda.tools.worktree import WorktreeTool
from koda.worktree import WorktreeManager
from koda.tui.renderer import RichRenderer

from koda.prompts.loader import load_default_prompts
from koda.commands import (
    CommandRegistry, HelpCommand, ModeSwitchCommand, SkillInvokeCommand,
    McpPromptInvokeCommand, CompactCommand, ClearCommand, ReviewCommand,
)
from koda.skills.registry import SkillRegistry
from koda.tools.read_skill import ReadSkillTool
from koda.tui.completer import SlashCompleter

from prompt_toolkit import PromptSession

VERSION = "0.1.0"


def create_provider(config: dict):
    provider_name = config["provider"]
    if provider_name == "openai":
        return OpenAIProvider(
            api_key=config["openai_api_key"],
            base_url=config["openai_base_url"],
            model=config["model"] or "gpt-4o",
        )
    elif provider_name == "local":
        base_url = config["openai_base_url"]
        if base_url == "https://api.openai.com/v1" or not base_url:
            print("错误：使用 local provider 时必须设置 OPENAI_BASE_URL 指向本地服务地址。")
            return None
        inner = OpenAIProvider(
            api_key=config["openai_api_key"] or "not-needed",
            base_url=base_url,
            model=config["model"] or "llama-3",
        )
        return ReActProvider(inner)
    else:
        return ClaudeProvider(
            api_key=config["anthropic_api_key"],
            base_url=config.get("anthropic_base_url", ""),
            model=config["model"] or "claude-3-5-sonnet-20241022",
        )


def create_permission_engine(
    config: dict, interactive: bool,
    auto_approve_tools: set[str] | None = None,
    readonly_tool_judge=None,
    sandbox_roots_provider=None,
) -> tuple:
    """根据配置构造 PermissionEngine，返回 (engine, error_message)。"""
    policy_path = Path(config["policy_file"])
    policy = merge_policy(load_policy(policy_path))

    mode = config["permission_mode"] or policy.mode
    if not mode:
        mode = "accept-edits"

    if not interactive and mode in ("ask", "plan"):
        return None, "非交互环境下不能使用 ask 或 plan 权限模式。"

    try:
        mode_enum = PermissionMode(mode)
    except ValueError:
        return None, f"未知的权限模式: {mode}"

    if not interactive and mode_enum == PermissionMode.ACCEPT_EDITS:
        # 非交互且没有显式指定模式时，应该拒绝；如果显式指定了 accept-edits，则允许
        if not config["permission_mode"]:
            return None, "非交互环境必须显式指定权限模式（如 --permission-mode bypass）。"

    sandbox_root = detect_sandbox_root(
        env_override=config["sandbox_root"] or policy.sandbox_root
    )
    engine = build_engine(
        mode_enum,
        sandbox_root,
        policy.blacklist_commands,
        policy.blacklist_paths,
        interactive=interactive,
        blacklist_tools=policy.blacklist_tools,
        auto_approve_tools=auto_approve_tools,
        readonly_tool_judge=readonly_tool_judge,
        sandbox_roots_provider=sandbox_roots_provider,
    )
    return engine, ""


def create_tools(provider, permission_engine=None, readonly_judge=None,
                 skill_index_text: str = "",
                 worktree_manager: WorktreeManager | None = None,
                 agent_registry=None) -> ToolRegistry:
    """构造工具注册表。"""
    cwd_provider = (lambda: worktree_manager.active_path) if worktree_manager else None
    tools = ToolRegistry()
    tools.register(ReadFileTool(cwd_provider=cwd_provider))
    tools.register(WriteFileTool(cwd_provider=cwd_provider))
    tools.register(ExecuteTool(cwd_provider=cwd_provider))
    tools.register(SearchTool())
    if worktree_manager:
        tools.register(WorktreeTool(worktree_manager))
    tools.register(SpawnAgentTool(
        provider=provider, tools=tools,
        permission_engine=permission_engine,
        readonly_judge=readonly_judge,
        skill_index_text=skill_index_text,
        agent_registry=agent_registry,
    ))
    return tools


def _print_response(provider, response: str | None) -> None:
    """流式 provider 已实时输出 token，这里只换行；非流式 provider 打印完整响应。"""
    if hasattr(provider, "chat_stream"):
        print()
    elif response:
        print(f"\n{response}")
    else:
        print()


async def _async_main(args) -> None:
    """异步主流程：MCP 发现与主循环共享同一 event loop。"""
    config = load_config()
    if args.provider:
        config["provider"] = args.provider
    if args.model:
        config["model"] = args.model
    if args.permission_mode:
        config["permission_mode"] = args.permission_mode

    provider_name = config["provider"]
    if provider_name == "claude" and not config["anthropic_api_key"]:
        print("错误：请在 .env 或环境变量中设置 ANTHROPIC_API_KEY。", file=sys.stderr)
        sys.exit(1)
    if provider_name == "openai" and not config["openai_api_key"]:
        print("错误：请在 .env 或环境变量中设置 OPENAI_API_KEY。", file=sys.stderr)
        sys.exit(1)

    provider = create_provider(config)
    if provider is None:
        sys.exit(1)

    renderer = RichRenderer()
    interactive = sys.stdin.isatty()

    # --- Skill 扫描（MCP 配置之后、create_tools 之前） ---
    skill_registry = SkillRegistry()
    skill_registry.scan(Path.cwd(), Path.home())
    skill_index_text = skill_registry.skill_index_text

    # --- Agent 角色扫描 ---
    from koda.agents.registry import AgentRegistry
    agent_registry = AgentRegistry()
    agent_registry.scan(Path.cwd(), Path.home())

    # --- WorktreeManager 构造（create_tools 之前） ---
    sandbox_root = detect_sandbox_root(
        env_override=config["sandbox_root"] or ""
    )
    worktree_manager = WorktreeManager(
        repo_root=sandbox_root, startup_cwd=Path.cwd(),
    )

    # --- MCP bootstrap ---
    mcp_cfg = load_mcp_config(Path.cwd(), Path.home())
    mcp_registry = MCPRegistry(mcp_cfg)
    tools = create_tools(
        provider, skill_index_text=skill_index_text,
        worktree_manager=worktree_manager,
        agent_registry=agent_registry,
    )

    if mcp_registry._sessions:
        # 异步发现 MCP 工具/资源/提示词
        mcp_tools, mcp_errors = await mcp_registry.discover_and_build(tools)
        for err_server, err in mcp_errors.items():
            renderer.render_status(f"MCP server '{err_server}' 连接失败: {err}（已跳过）")
        if mcp_tools:
            renderer.render_status(f"MCP: 已加载 {len(mcp_tools)} 个工具")

        await mcp_registry.discover_resources()
        await mcp_registry.discover_prompts()

        # 注册内置 MCP 工具（资源读取、提示词使用）
        from koda.mcp.tools import ReadResourceTool, UseMcpPromptTool
        tools.register(ReadResourceTool(mcp_registry))
        tools.register(UseMcpPromptTool(mcp_registry))
    else:
        mcp_tools = []

    # --- 权限引擎（MCP 发现完成后，注入 auto_approve/readonly_judge） ---
    auto_approve = mcp_registry.auto_approve_tools() if mcp_tools else None
    readonly_judge = mcp_registry.readonly_judge() if mcp_tools else None

    permission_engine, err = create_permission_engine(
        config, interactive,
        auto_approve_tools=auto_approve,
        readonly_tool_judge=readonly_judge,
        sandbox_roots_provider=worktree_manager.current_sandbox_roots,
    )
    if permission_engine is None:
        print(f"错误：{err}", file=sys.stderr)
        sys.exit(1)

    # 更新 SpawnAgentTool 的 readonly_judge
    spawn_tool = tools._tools.get("spawn_agent")
    if spawn_tool is not None:
        spawn_tool._readonly_judge = readonly_judge

    # --- Skill 注册（read_skill 工具 + /skill 命令） ---
    if not skill_registry.is_empty:
        tools.register(ReadSkillTool(skill_registry))

    agent_index_text = agent_registry.agent_index_text
    prompt_composer = load_default_prompts(
        skill_index_text=skill_index_text,
        agent_index_text=agent_index_text,
    )

    # 构造上下文压缩器（Compactor），仅主 Agent 注入
    token_counter = TokenCounter()
    compactor_config = CompactorConfig(context_window=provider.context_window)
    compactor = Compactor(
        provider=provider,
        token_counter=token_counter,
        config=compactor_config,
        renderer=renderer,
    )

    loop = AgentLoop(
        provider=provider,
        tools=tools,
        renderer=renderer,
        prompt_composer=prompt_composer,
        permission_engine=permission_engine,
        compactor=compactor,
    )

    # 组装 slash command 内置命令框架
    commands = CommandRegistry()

    # 1) 权限模式命令（最高优先级）
    for pm in PermissionMode:
        commands.register(ModeSwitchCommand(pm.value, pm, permission_engine, interactive))

    # 2) MCP prompt 命令（名含 '.', 与 skill/模式名正交）
    for srv, pname, pdesc in mcp_registry.list_all_prompts():
        commands.register(McpPromptInvokeCommand(mcp_registry, srv, pname, pdesc))

    # 3) Skill 命令（最低优先级；与保留名冲突跳过+警告）
    RESERVED = {"ask", "plan", "accept-edits", "bypass", "help",
                "compact", "clear", "review"}
    for sname in skill_registry.names:
        if sname in RESERVED:
            print(f"警告：skill '{sname}' 与保留命令冲突，跳过其 slash 注册。", file=sys.stderr)
            continue
        commands.register(SkillInvokeCommand(skill_registry, sname, skill_registry.get_description(sname)))

    commands.register(HelpCommand(commands))

    # 4) compact / clear / review（会话管理 + 代码审查，Skill 之后注册）
    commands.register(CompactCommand(loop, compactor, token_counter, tools))
    commands.register(ClearCommand(loop))
    commands.register(ReviewCommand(Path.cwd()))

    # 诊断：启动时打印已注册 slash 命令概况到 stderr
    _skill_names = [n for n in skill_registry.names if n not in RESERVED]
    print(
        f"[slash] 已注册 {len(commands.list_commands())} 个命令 | "
        f"模式 4 + mcp prompts {sum(1 for _ in mcp_registry.list_all_prompts())} + "
        f"skills {len(_skill_names)} {sorted(_skill_names)} | "
        f"cwd={Path.cwd()!s}",
        file=sys.stderr,
    )

    # 创建 prompt_toolkit PromptSession（挂载 SlashCompleter）
    session = PromptSession(
        completer=SlashCompleter(commands),
        complete_while_typing=True,
    )

    try:
        if args.prompt:
            response = await loop.run(args.prompt)
            renderer.print_markdown(response)
            return

        print(f"Koda2 v{VERSION} ({provider_name}) — 输入 'quit' 退出，/help 查看命令。")
        while True:
            try:
                user_input = await session.prompt_async("\n> ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            stripped = user_input.strip()
            if stripped == "quit":
                break
            if not stripped:
                continue
            if stripped.startswith("/"):
                result = await commands.dispatch(stripped)
                if result is None:
                    # 未命中本地命令，原样送 LLM（让 PromptRouter 的 command trigger 接管）
                    response = await loop.run(user_input)
                    _print_response(provider, response)
                elif result.action == "inject":
                    response = await loop.run(result.text)
                    _print_response(provider, response)
                # handled: 命令已自行打印，继续 prompt
                continue
            response = await loop.run(user_input)
            _print_response(provider, response)
    finally:
        await mcp_registry.close_all()


def main() -> None:
    parser = argparse.ArgumentParser(prog="koda", description="Koda2 AI Coding Agent")
    parser.add_argument("--provider", choices=["claude", "openai", "local"], help="选择 LLM provider")
    parser.add_argument("--model", help="模型名称覆盖")
    parser.add_argument("--version", action="version", version=f"Koda2 v{VERSION}")
    parser.add_argument(
        "-p", "--prompt", default=None,
        help="单次提示词（非交互模式）",
    )
    parser.add_argument(
        "--permission-mode",
        choices=["ask", "accept-edits", "plan", "bypass"],
        help="权限模式（默认 accept-edits）",
    )
    args = parser.parse_args()
    asyncio.run(_async_main(args))


if __name__ == "__main__":
    main()
