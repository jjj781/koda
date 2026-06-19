"""CLI 入口点，argparse 实现。"""
import argparse
import asyncio
from koda.config import load_config
from koda.llm.claude import ClaudeProvider
from koda.agent.loop import AgentLoop
from koda.tools.base import ToolRegistry
from koda.tools.read_file import ReadFileTool
from koda.tools.write_file import WriteFileTool
from koda.tools.execute import ExecuteTool
from koda.tools.search import SearchTool
from koda.tui.renderer import RichRenderer


def main() -> None:
    parser = argparse.ArgumentParser(prog="koda", description="Koda2 AI Coding Agent")
    args = parser.parse_args()

    config = load_config()
    if not config["anthropic_api_key"]:
        print("错误：请在 .env 或环境变量中设置 ANTHROPIC_API_KEY。")
        return

    tools = ToolRegistry()
    tools.register(ReadFileTool())
    tools.register(WriteFileTool())
    tools.register(ExecuteTool())
    tools.register(SearchTool())

    provider = ClaudeProvider(
        api_key=config["anthropic_api_key"],
        base_url=config.get("anthropic_base_url", ""),
        model=config.get("model", "claude-3-5-sonnet-20241022"),
    )
    renderer = RichRenderer()
    loop = AgentLoop(provider=provider, tools=tools, renderer=renderer)

    print("Koda2 就绪。输入 'quit' 退出。")
    while True:
        try:
            user_input = input("\n> ")
        except EOFError:
            break
        if user_input.strip() == "quit":
            break
        if not user_input.strip():
            continue
        response = asyncio.run(loop.run(user_input))
        # 流式输出已实时打印 token，非流式路径（回退）由下方输出
        if response:
            print(f"\n{response}")
        else:
            print()


if __name__ == "__main__":
    main()
