"""CLI 入口点，argparse 实现。"""
import argparse
import asyncio
import sys
from koda.config import load_config
from koda.llm.claude import ClaudeProvider
from koda.llm.openai import OpenAIProvider
from koda.llm.react import ReActProvider
from koda.agent.loop import AgentLoop
from koda.tools.base import ToolRegistry
from koda.tools.read_file import ReadFileTool
from koda.tools.write_file import WriteFileTool
from koda.tools.execute import ExecuteTool
from koda.tools.search import SearchTool
from koda.tools.spawn_agent import SpawnAgentTool
from koda.tui.renderer import RichRenderer

from koda.prompts.loader import load_default_prompts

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


def create_tools(provider) -> ToolRegistry:
    """构造工具注册表。"""
    tools = ToolRegistry()
    tools.register(ReadFileTool())
    tools.register(WriteFileTool())
    tools.register(ExecuteTool())
    tools.register(SearchTool())
    tools.register(SpawnAgentTool(provider=provider, tools=tools))
    return tools


def _print_response(provider, response: str | None) -> None:
    """流式 provider 已实时输出 token，这里只换行；非流式 provider 打印完整响应。"""
    if hasattr(provider, "chat_stream"):
        print()
    elif response:
        print(f"\n{response}")
    else:
        print()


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
        "--task", default=None,
        help="显式选择任务提示词（如 implement/refactor/debug）",
    )
    args = parser.parse_args()

    config = load_config()
    if args.provider:
        config["provider"] = args.provider
    if args.model:
        config["model"] = args.model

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
    tools = create_tools(provider)
    prompt_composer = load_default_prompts()

    loop = AgentLoop(provider=provider, tools=tools, renderer=renderer, prompt_composer=prompt_composer)

    explicit_task = args.task

    if args.prompt:
        response = asyncio.run(loop.run(args.prompt, explicit_task=explicit_task))
        renderer.print_markdown(response)
        return

    print(f"Koda2 v{VERSION} ({provider_name}) — 输入 'quit' 退出，/help 查看命令。")
    while True:
        try:
            user_input = input("\n> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        stripped = user_input.strip()
        if stripped == "quit":
            break
        if not stripped:
            continue
        if stripped.startswith("/mode "):
            explicit_task = stripped.split(None, 1)[1]
            print(f"已切换任务模式: {explicit_task}")
            continue
        if stripped == "/help":
            print("可用命令：")
            print("  quit              退出")
            print("  /mode <task>      切换任务模式")
            print("  /help             显示此帮助")
            print("可用任务模式：")
            for name in prompt_composer.list_tasks():
                print(f"  {name}")
            continue
        response = asyncio.run(loop.run(user_input, explicit_task=explicit_task))
        _print_response(provider, response)


if __name__ == "__main__":
    main()
