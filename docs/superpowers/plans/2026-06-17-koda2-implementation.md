# Koda2 实施计划

> **给执行 Agent 的说明：** 必须使用子技能 `superpowers:subagent-driven-development`（推荐）或 `superpowers:executing-plans` 来逐个任务实施本计划。步骤使用 checkbox（`- [ ]`）语法追踪进度。

**目标：** 用 Python 构建一个命令行 AI Coding Agent（Koda2），支持多 LLM provider、核心工具调用、Rich 终端 UI 和多 Agent 编排——分 6 个纵向切片交付。

**架构：** 异步优先的 Agent 循环（`asyncio`），通过 `chat(messages, tools) -> Message` 接口接入可插拔的 LLM Provider。工具以 JSON Schema 定义，通过注册中心路由。终端 UI 用 Rich 渲染。子 Agent 是共享 ToolRegistry 的独立 AgentLoop 实例，以工具调用方式触发。

**技术栈：** Python 3.12+、`anthropic`、`openai`、`rich`、`python-dotenv`、`pytest` + `pytest-asyncio`、`argparse`

---

## 切片 1："Hello Koda"——最小骨架

**涉及文件：** 15 个新文件。项目脚手架 → 配置 → LLM 数据类型 → Provider 基类 → Claude 适配器 → 文本 REPL。

> **注意：** 本切片实现的是单轮对话（每次 `run()` 创建全新消息列表），多轮对话历史在切片 2 的 Task 2.6 中加入。

### 任务 1.1：项目脚手架

**文件：**
- 新建：`pyproject.toml`
- 新建：`src/koda/__init__.py`
- 新建：`src/koda/__main__.py`
- 新建：`src/koda/cli.py`

- [ ] **步骤 1：编写 `pyproject.toml`**

```toml
[build-system]
requires = ["setuptools>=68.0"]
build-backend = "setuptools.backends._legacy:_Backend"

[project]
name = "koda2"
version = "0.1.0"
requires-python = ">=3.12"
dependencies = [
    "anthropic>=0.34.0",
    "openai>=1.50.0",
    "rich>=13.0.0",
    "python-dotenv>=1.0.0",
]

[project.optional-dependencies]
dev = [
    "pytest>=8.0.0",
    "pytest-asyncio>=0.24.0",
]

[project.scripts]
koda = "koda.cli:main"

[tool.pytest.ini_options]
asyncio_mode = "auto"
```

- [ ] **步骤 2：编写 `src/koda/__init__.py`**

```python
"""Koda2 — CLI AI Coding Agent。"""
```

- [ ] **步骤 3：编写 `src/koda/__main__.py`**

```python
"""`python -m koda` 的入口点。"""
from koda.cli import main

main()
```

- [ ] **步骤 4：编写 `src/koda/cli.py`（骨架）**

```python
"""CLI 入口点，argparse 实现。"""
import argparse


def main() -> None:
    parser = argparse.ArgumentParser(prog="koda", description="Koda2 AI Coding Agent")
    parser.parse_args()
    print("Koda2 启动中...")
```

- [ ] **步骤 5：验证骨架能跑通**

执行：`python -m koda --help`
预期：打印帮助文本，退出码 0。

执行：`python -c "import koda; print(koda.__doc__)"`
预期：打印 "Koda2 — CLI AI Coding Agent。"

- [ ] **步骤 6：提交**

```bash
git add pyproject.toml src/koda/__init__.py src/koda/__main__.py src/koda/cli.py
git commit -m "feat: 添加项目脚手架，含 pyproject.toml 和入口点"
```

### 任务 1.2：配置系统

**文件：**
- 新建：`src/koda/config.py`
- 新建：`tests/test_config.py`
- 新建：`.env.example`

- [ ] **步骤 1：编写会失败的测试**

创建 `tests/test_config.py`：

```python
import os
from koda.config import load_config


def test_load_config_从环境变量读取_api_key(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test-key")
    cfg = load_config()
    assert cfg["anthropic_api_key"] == "sk-ant-test-key"


def test_load_config_key_不存在时返回空字符串(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    cfg = load_config()
    assert cfg["anthropic_api_key"] == ""
```

- [ ] **步骤 2：运行测试确认失败**

执行：`pytest tests/test_config.py -v`
预期：失败，报 `ModuleNotFoundError: No module named 'koda.config'`

- [ ] **步骤 3：编写 `src/koda/config.py`**

```python
"""从 .env 和环境变量加载配置。"""
import os
from dotenv import load_dotenv


def load_config() -> dict:
    load_dotenv()
    return {
        "anthropic_api_key": os.getenv("ANTHROPIC_API_KEY", ""),
    }
```

- [ ] **步骤 4：编写 `.env.example`**

```
ANTHROPIC_API_KEY=sk-ant-your-key-here
```

- [ ] **步骤 5：运行测试确认通过**

执行：`pytest tests/test_config.py -v`
预期：2 PASS

- [ ] **步骤 6：提交**

```bash
git add src/koda/config.py tests/test_config.py .env.example
git commit -m "feat: 添加配置加载器，支持 dotenv"
```

### 任务 1.3：LLM 统一类型

**文件：**
- 新建：`src/koda/llm/__init__.py`
- 新建：`src/koda/llm/types.py`

- [ ] **步骤 1：编写 `src/koda/llm/__init__.py`**

```python
"""LLM provider 抽象层。"""
```

- [ ] **步骤 2：编写 `src/koda/llm/types.py`**

```python
"""跨 provider 的统一消息类型。"""
from dataclasses import dataclass, field


@dataclass
class ToolCall:
    id: str
    name: str
    args: dict


@dataclass
class ToolResult:
    tool_call_id: str
    content: str
    is_error: bool = False


@dataclass
class Message:
    role: str  # "user" | "assistant" | "system"
    content: str | None = None
    tool_calls: list[ToolCall] | None = None
    tool_results: list[ToolResult] | None = None
```

- [ ] **步骤 3：验证导入正常**

执行：`python -c "from koda.llm.types import Message, ToolCall, ToolResult; print('OK')"`
预期：打印 "OK"

- [ ] **步骤 4：提交**

```bash
git add src/koda/llm/__init__.py src/koda/llm/types.py
git commit -m "feat: 添加 LLM 统一类型（Message、ToolCall、ToolResult）"
```

### 任务 1.4：Provider 抽象基类

**文件：**
- 新建：`src/koda/llm/base.py`
- 新建：`tests/test_llm_base.py`

- [ ] **步骤 1：编写会失败的测试**

创建 `tests/test_llm_base.py`：

```python
import pytest
from koda.llm.base import AbstractProvider
from koda.llm.types import Message


def test_不能直接实例化抽象_provider():
    with pytest.raises(TypeError):
        AbstractProvider()


def test_具体_provider_必须实现_chat_方法():
    class Incomplete(AbstractProvider):
        pass
    with pytest.raises(TypeError):
        Incomplete()


async def test_实现了_chat_的具体_provider_可以正常工作():
    class Working(AbstractProvider):
        async def chat(self, messages, tools):
            return Message(role="assistant", content="hello")

    provider = Working()
    result = await provider.chat([Message(role="user", content="hi")], tools=[])
    assert result.role == "assistant"
    assert result.content == "hello"
```

- [ ] **步骤 2：运行测试确认失败**

执行：`pytest tests/test_llm_base.py -v`
预期：失败，报 `ModuleNotFoundError`

- [ ] **步骤 3：编写 `src/koda/llm/base.py`**

```python
"""LLM provider 抽象基类。"""
from abc import ABC, abstractmethod
from koda.llm.types import Message


class AbstractProvider(ABC):
    @abstractmethod
    async def chat(self, messages: list[Message], tools: list[dict]) -> Message:
        """向 LLM 发送消息，返回 assistant Message。"""
        ...
```

- [ ] **步骤 4：运行测试确认通过**

执行：`pytest tests/test_llm_base.py -v`
预期：3 PASS

- [ ] **步骤 5：提交**

```bash
git add src/koda/llm/base.py tests/test_llm_base.py
git commit -m "feat: 添加 AbstractProvider 基类"
```

### 任务 1.5：Claude Provider 适配器

**文件：**
- 新建：`src/koda/llm/claude.py`
- 新建：`tests/test_llm_claude.py`

- [ ] **步骤 1：编写会失败的测试**

创建 `tests/test_llm_claude.py`：

```python
from koda.llm.claude import ClaudeProvider
from koda.llm.types import Message


def test_claude_provider_用_api_key_初始化():
    provider = ClaudeProvider(api_key="sk-ant-test")
    assert provider.api_key == "sk-ant-test"



async def test_claude_provider_发送消息并返回响应():
    provider = ClaudeProvider(api_key="sk-ant-test")
    messages = [Message(role="user", content="Say hello")]
    response = await provider.chat(messages, tools=[])

    assert isinstance(response, Message)
    assert response.role == "assistant"
    assert response.content is not None
    assert "hello" in response.content.lower()
```

- [ ] **步骤 2：运行测试确认失败**

执行：`pytest tests/test_llm_claude.py -v`
预期：失败，报 `ModuleNotFoundError`

- [ ] **步骤 3：编写 `src/koda/llm/claude.py`**

```python
"""Anthropic Claude provider 适配器。"""
from anthropic import AsyncAnthropic
from koda.llm.base import AbstractProvider
from koda.llm.types import Message


class ClaudeProvider(AbstractProvider):
    def __init__(self, api_key: str):
        self.api_key = api_key
        self._client = AsyncAnthropic(api_key=api_key)

    async def chat(self, messages: list[Message], tools: list[dict]) -> Message:
        system_parts = []
        user_assistant_msgs = []
        for m in messages:
            if m.role == "system":
                system_parts.append(m.content or "")
            else:
                user_assistant_msgs.append({"role": m.role, "content": m.content or ""})

        kwargs = {
            "model": "claude-sonnet-4-20250514",
            "max_tokens": 4096,
            "messages": user_assistant_msgs,
        }
        if system_parts:
            kwargs["system"] = "\n".join(system_parts)
        if tools:
            kwargs["tools"] = tools

        response = await self._client.messages.create(**kwargs)
        text = "".join(
            block.text for block in response.content if block.type == "text"
        )
        return Message(role="assistant", content=text)
```

- [ ] **步骤 4：运行测试确认通过（需要真实 key，可能会失败）**

执行：`pytest tests/test_llm_claude.py -v`
预期：`test_claude_provider_initializes_with_api_key` 通过；chat 测试无真实 key 时可以 SKIP。

- [ ] **步骤 5：提交**

```bash
git add src/koda/llm/claude.py tests/test_llm_claude.py
git commit -m "feat: 添加 Claude provider 适配器"
```

### 任务 1.6：文本 REPL

**文件：**
- 修改：`src/koda/cli.py`
- 新建：`src/koda/agent/__init__.py`
- 新建：`src/koda/agent/loop.py`（最小版本）

- [ ] **步骤 1：编写 `src/koda/agent/__init__.py`**

```python
"""Agent 循环和子 Agent 编排。"""
```

- [ ] **步骤 2：更新 `src/koda/cli.py` 为文本 REPL**

```python
"""CLI 入口点，argparse 实现。"""
import argparse
import asyncio
from koda.config import load_config
from koda.llm.claude import ClaudeProvider
from koda.agent.loop import AgentLoop


def main() -> None:
    parser = argparse.ArgumentParser(prog="koda", description="Koda2 AI Coding Agent")
    args = parser.parse_args()

    config = load_config()
    if not config["anthropic_api_key"]:
        print("错误：请在 .env 或环境变量中设置 ANTHROPIC_API_KEY。")
        return

    provider = ClaudeProvider(api_key=config["anthropic_api_key"])
    loop = AgentLoop(provider=provider, tools=[], renderer=None)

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
        print(f"\n{response}")


if __name__ == "__main__":
    main()
```

- [ ] **步骤 3：编写 `src/koda/agent/loop.py`（最小版本）**

```python
"""Agent 循环——反复调用 LLM 直到返回纯文本。"""
from koda.llm.types import Message


class AgentLoop:
    def __init__(self, provider, tools, renderer):
        self.provider = provider
        self.tools = tools
        self.renderer = renderer

    async def run(self, user_input: str) -> str:
        messages = [Message(role="user", content=user_input)]
        response = await self.provider.chat(messages, self.tools)
        return response.content or "（无响应）"
```

- [ ] **步骤 4：验证文本 REPL 能正常工作**

执行：`python -m koda`（需设置有效的 ANTHROPIC_API_KEY）
输入："1+1 = ?"
预期：Claude 回复答案。

- [ ] **步骤 5：提交**

```bash
git add src/koda/cli.py src/koda/agent/__init__.py src/koda/agent/loop.py
git commit -m "feat: 添加文本 REPL 循环，集成 Claude"
```

---

## 切片 2："Tool Loop"——Agent 核心循环

**涉及文件：** 7 个新建，1 个修改。工具抽象 + 4 个工具 + 完整 Agent 循环。

### 任务 2.1：Tool 基类和注册中心

**文件：**
- 新建：`src/koda/tools/__init__.py`
- 新建：`src/koda/tools/base.py`
- 新建：`tests/test_tools_base.py`

- [ ] **步骤 1：编写 `src/koda/tools/__init__.py`**

```python
"""工具抽象和核心工具实现。"""
```

- [ ] **步骤 2：编写会失败的测试**

创建 `tests/test_tools_base.py`：

```python
import pytest
from koda.tools.base import Tool, ToolRegistry


def test_不能直接实例化抽象_tool():
    with pytest.raises(TypeError):
        Tool()


def test_具体_tool_必须有_name_和_execute():
    class BadTool(Tool):
        pass
    with pytest.raises(TypeError):
        BadTool()


def test_具体_tool_注册并执行():
    class HelloTool(Tool):
        name = "hello"
        description = "打招呼"
        parameters = {"type": "object", "properties": {"name": {"type": "string"}}}

        async def execute(self, name="World"):
            return f"你好, {name}!"

    tool = HelloTool()
    assert tool.name == "hello"
    assert tool.description == "打招呼"


def test_注册中心注册和路由():
    class EchoTool(Tool):
        name = "echo"
        description = "回显输入"
        parameters = {"type": "object", "properties": {"text": {"type": "string"}}}

        async def execute(self, text=""):
            return text

    registry = ToolRegistry()
    registry.register(EchoTool())
    tool = registry.route("echo")
    assert tool.name == "echo"


def test_注册中心路由不存在的工具抛出异常():
    registry = ToolRegistry()
    with pytest.raises(KeyError):
        registry.route("nonexistent")


def test_注册中心_get_schemas_返回工具定义():
    class EchoTool(Tool):
        name = "echo"
        description = "回显"
        parameters = {"type": "object", "properties": {"text": {"type": "string"}}}

    registry = ToolRegistry()
    registry.register(EchoTool())
    schemas = registry.get_schemas()
    assert len(schemas) == 1
    assert schemas[0]["name"] == "echo"
```

- [ ] **步骤 3：运行测试确认失败**

执行：`pytest tests/test_tools_base.py -v`
预期：失败，报 `ModuleNotFoundError`

- [ ] **步骤 4：编写 `src/koda/tools/base.py`**

```python
"""Tool 基类和注册中心。"""
from abc import ABC, abstractmethod


class Tool(ABC):
    name: str
    description: str
    parameters: dict  # 工具参数的 JSON Schema

    @abstractmethod
    async def execute(self, **kwargs) -> str:
        """执行工具，返回结果字符串。"""
        ...


class ToolRegistry:
    def __init__(self):
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        self._tools[tool.name] = tool

    def route(self, name: str) -> Tool:
        if name not in self._tools:
            raise KeyError(f"工具 '{name}' 未注册")
        return self._tools[name]

    def get_schemas(self) -> list[dict]:
        schemas = []
        for tool in self._tools.values():
            schemas.append({
                "name": tool.name,
                "description": tool.description,
                "input_schema": tool.parameters,
            })
        return schemas
```

- [ ] **步骤 5：运行测试确认通过**

执行：`pytest tests/test_tools_base.py -v`
预期：6 PASS

- [ ] **步骤 6：提交**

```bash
git add src/koda/tools/__init__.py src/koda/tools/base.py tests/test_tools_base.py
git commit -m "feat: 添加 Tool 基类和 ToolRegistry"
```

### 任务 2.2：读文件工具

**文件：**
- 新建：`src/koda/tools/read_file.py`
- 新建：`tests/test_tools_read_file.py`

- [ ] **步骤 1：编写会失败的测试**

创建 `tests/test_tools_read_file.py`：

```python
from koda.tools.read_file import ReadFileTool


async def test_read_file_返回文件内容(tmp_path):
    f = tmp_path / "test.txt"
    f.write_text("hello world")

    tool = ReadFileTool()
    result = await tool.execute(path=str(f))
    assert result == "hello world"


async def test_read_file_文件不存在时返回错误():
    tool = ReadFileTool()
    result = await tool.execute(path="/does/not/exist.txt")
    assert "不存在" in result or "Error" in result


async def test_read_file_文件过大时拒绝读取(tmp_path):
    f = tmp_path / "big.txt"
    f.write_text("x" * (1024 * 1024 + 1))  # 超过 1MB
    tool = ReadFileTool()
    result = await tool.execute(path=str(f))
    assert "过大" in result
```

- [ ] **步骤 2：运行测试确认失败**

执行：`pytest tests/test_tools_read_file.py -v`
预期：失败，报 `ModuleNotFoundError`

- [ ] **步骤 3：编写 `src/koda/tools/read_file.py`**

```python
"""读文件工具。"""
from pathlib import Path
from koda.tools.base import Tool

MAX_FILE_SIZE = 1024 * 1024  # 1MB


class ReadFileTool(Tool):
    name = "read_file"
    description = "读取指定路径的文件内容。"
    parameters = {
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "要读取的文件路径"}
        },
        "required": ["path"],
    }

    async def execute(self, path: str) -> str:
        try:
            p = Path(path)
            if not p.exists():
                return f"读取文件出错: 文件不存在: {path}"
            if p.stat().st_size > MAX_FILE_SIZE:
                return f"读取文件出错: 文件过大（{p.stat().st_size} 字节），请用搜索工具查找特定内容。"
            return p.read_text(encoding="utf-8")
        except Exception as e:
            return f"读取文件出错: {e}"
```

- [ ] **步骤 4：运行测试确认通过**

执行：`pytest tests/test_tools_read_file.py -v`
预期：2 PASS

- [ ] **步骤 5：提交**

```bash
git add src/koda/tools/read_file.py tests/test_tools_read_file.py
git commit -m "feat: 添加 read_file 工具"
```

### 任务 2.3：写文件工具

**文件：**
- 新建：`src/koda/tools/write_file.py`
- 新建：`tests/test_tools_write_file.py`

- [ ] **步骤 1：编写会失败的测试**

创建 `tests/test_tools_write_file.py`：

```python
from koda.tools.write_file import WriteFileTool


async def test_write_file_创建并写入(tmp_path):
    f = tmp_path / "output.txt"
    tool = WriteFileTool()
    result = await tool.execute(path=str(f), content="hello")
    assert f.read_text() == "hello"
    assert "OK" in result


async def test_write_file_覆盖已有文件(tmp_path):
    f = tmp_path / "existing.txt"
    f.write_text("old")
    tool = WriteFileTool()
    result = await tool.execute(path=str(f), content="new")
    assert f.read_text() == "new"
```

- [ ] **步骤 2：运行测试确认失败**

执行：`pytest tests/test_tools_write_file.py -v`
预期：失败，报 `ModuleNotFoundError`

- [ ] **步骤 3：编写 `src/koda/tools/write_file.py`**

```python
"""写文件工具。"""
from pathlib import Path
from koda.tools.base import Tool


class WriteFileTool(Tool):
    name = "write_file"
    description = "将内容写入文件，创建或覆盖文件。"
    parameters = {
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "要写入的文件路径"},
            "content": {"type": "string", "description": "要写入的内容"},
        },
        "required": ["path", "content"],
    }

    async def execute(self, path: str, content: str) -> str:
        try:
            Path(path).parent.mkdir(parents=True, exist_ok=True)
            Path(path).write_text(content, encoding="utf-8")
            return "OK"
        except Exception as e:
            return f"写入文件出错: {e}"
```

- [ ] **步骤 4：运行测试确认通过**

执行：`pytest tests/test_tools_write_file.py -v`
预期：2 PASS

- [ ] **步骤 5：提交**

```bash
git add src/koda/tools/write_file.py tests/test_tools_write_file.py
git commit -m "feat: 添加 write_file 工具"
```

### 任务 2.4：执行命令工具

**文件：**
- 新建：`src/koda/tools/execute.py`
- 新建：`tests/test_tools_execute.py`

- [ ] **步骤 1：编写会失败的测试**

创建 `tests/test_tools_execute.py`：

```python
import sys
from koda.tools.execute import ExecuteTool, EXECUTE_TIMEOUT


async def test_execute_运行_shell_命令():
    cmd = "echo hello"
    tool = ExecuteTool()
    result = await tool.execute(cmd=cmd)
    assert "hello" in result.lower()


async def test_execute_返回错误输出():
    tool = ExecuteTool()
    result = await tool.execute(cmd="nonexistentcommand12345")
    assert "错误" in result or "Error" in result


async def test_execute_有超时常量():
    assert EXECUTE_TIMEOUT > 0
```

- [ ] **步骤 2：运行测试确认失败**

执行：`pytest tests/test_tools_execute.py -v`
预期：失败，报 `ModuleNotFoundError`

- [ ] **步骤 3：编写 `src/koda/tools/execute.py`**

```python
"""Shell 命令执行工具。"""
import asyncio
from koda.tools.base import Tool

EXECUTE_TIMEOUT = 60  # 秒


class ExecuteTool(Tool):
    name = "execute"
    description = "执行 shell 命令并返回输出。"
    parameters = {
        "type": "object",
        "properties": {
            "cmd": {"type": "string", "description": "要执行的 shell 命令"}
        },
        "required": ["cmd"],
    }

    async def execute(self, cmd: str) -> str:
        try:
            proc = await asyncio.create_subprocess_shell(
                cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, stderr = await asyncio.wait_for(
                proc.communicate(), timeout=EXECUTE_TIMEOUT
            )
            if proc.returncode != 0:
                return f"错误（退出码 {proc.returncode}）: {stderr.decode().strip()}"
            return stdout.decode().strip() or "OK"
        except asyncio.TimeoutError:
            return f"错误：命令超时（{EXECUTE_TIMEOUT}s）: {cmd}"
        except Exception as e:
            return f"执行命令出错: {e}"
```

- [ ] **步骤 4：运行测试确认通过**

执行：`pytest tests/test_tools_execute.py -v`
预期：2 PASS

- [ ] **步骤 5：提交**

```bash
git add src/koda/tools/execute.py tests/test_tools_execute.py
git commit -m "feat: 添加 execute 命令执行工具"
```

### 任务 2.5：搜索工具（Grep + Glob 合一）

**文件：**
- 新建：`src/koda/tools/search.py`
- 新建：`tests/test_tools_search.py`

- [ ] **步骤 1：编写会失败的测试**

创建 `tests/test_tools_search.py`：

```python
from koda.tools.search import SearchTool


async def test_search_grep_找到匹配(tmp_path):
    f = tmp_path / "code.py"
    f.write_text("def hello():\n    pass\n")
    tool = SearchTool()
    result = await tool.execute(pattern="def hello", path=str(tmp_path), mode="grep")
    assert "code.py" in result
    assert "def hello" in result


async def test_search_grep_无匹配(tmp_path):
    f = tmp_path / "code.py"
    f.write_text("x = 1\n")
    tool = SearchTool()
    result = await tool.execute(pattern="nothinghere", path=str(tmp_path), mode="grep")
    assert "未找到" in result or "No matches" in result or result == ""


async def test_search_glob_找到文件(tmp_path):
    (tmp_path / "a.py").write_text("x")
    (tmp_path / "b.js").write_text("y")
    tool = SearchTool()
    result = await tool.execute(pattern="*.py", path=str(tmp_path), mode="glob")
    assert "a.py" in result
    assert "b.js" not in result
```

- [ ] **步骤 2：运行测试确认失败**

执行：`pytest tests/test_tools_search.py -v`
预期：失败，报 `ModuleNotFoundError`

- [ ] **步骤 3：编写 `src/koda/tools/search.py`**

```python
"""搜索工具——按内容 grep 或按文件名 glob。"""
import asyncio
import re
from pathlib import Path
from koda.tools.base import Tool


class SearchTool(Tool):
    name = "search"
    description = (
        "在目录中搜索文件。mode='grep' 按正则匹配文件内容，"
        "mode='glob' 按文件名模式匹配（如 '*.py'、'**/*.ts'）。"
    )
    parameters = {
        "type": "object",
        "properties": {
            "pattern": {"type": "string", "description": "正则（grep）或 glob 模式（glob）"},
            "path": {"type": "string", "description": "搜索的目录或文件"},
            "mode": {
                "type": "string",
                "enum": ["grep", "glob"],
                "description": "搜索模式：grep 按内容搜，glob 按文件名搜",
            },
        },
        "required": ["pattern", "path", "mode"],
    }

    async def execute(self, pattern: str, path: str, mode: str) -> str:
        try:
            base = Path(path)
            if mode == "grep":
                return await asyncio.to_thread(self._grep, pattern, base)
            elif mode == "glob":
                return await asyncio.to_thread(self._glob, pattern, base)
            else:
                return f"未知模式: {mode}"
        except Exception as e:
            return f"搜索出错: {e}"

    def _grep(self, pattern: str, base: Path) -> str:
        results = []
        targets = [base] if base.is_file() else list(base.rglob("*"))
        compiled = re.compile(pattern)
        for f in targets:
            if not f.is_file():
                continue
            try:
                for i, line in enumerate(f.read_text(errors="replace").splitlines(), 1):
                    if compiled.search(line):
                        results.append(f"{f}:{i}: {line.strip()}")
            except Exception:
                continue
        return "\n".join(results) if results else "未找到匹配。"

    def _glob(self, pattern: str, base: Path) -> str:
        matches = sorted(base.glob(pattern))
        rel_matches = [str(m.relative_to(base)) for m in matches if m.is_file()]
        return "\n".join(rel_matches) if rel_matches else "未找到文件。"
```

- [ ] **步骤 4：运行测试确认通过**

执行：`pytest tests/test_tools_search.py -v`
预期：3 PASS

- [ ] **步骤 5：提交**

```bash
git add src/koda/tools/search.py tests/test_tools_search.py
git commit -m "feat: 添加 search 搜索工具（grep + glob 合一）"
```

### 任务 2.6：完整 Agent 循环 + 工具路由

**文件：**
- 修改：`src/koda/agent/loop.py`
- 修改：`src/koda/cli.py`
- 修改：`src/koda/llm/claude.py`（增加 tool call 解析）
- 新建：`tests/test_agent_loop.py`

- [ ] **步骤 1：增量修改 `src/koda/llm/claude.py`，添加 tool call 解析**

> **注意：** 不要替换整个文件，只添加新的辅助函数并修改 `chat()` 方法。保留 `__init__` 签名不变（含 `base_url` 和 `model` 参数）。

在 `claude.py` 顶部 import 行后添加两个辅助函数：

```python
def _to_anthropic_tool(schema: dict) -> dict:
    return {
        "name": schema["name"],
        "description": schema["description"],
        "input_schema": schema["input_schema"],
    }


def _from_anthropic_content(content_blocks: list) -> tuple[str | None, list[ToolCall]]:
    text_parts = []
    tool_calls = []
    for block in content_blocks:
        if block.type == "text":
            text_parts.append(block.text)
        elif block.type == "tool_use":
            tool_calls.append(ToolCall(
                id=block.id,
                name=block.name,
                args=block.input,
            ))
    return "".join(text_parts) or None, tool_calls
```

然后替换 `chat()` 方法为以下版本（添加 tool_result 解析、tool_use 输出、避免重复消息）：

```python
async def chat(self, messages: list[Message], tools: list[dict]) -> Message:
    system_parts = []
    user_assistant_msgs = []
    for m in messages:
        if m.role == "system":
            system_parts.append(m.content or "")
        elif m.role == "tool_result":
            # tool_result 角色转为 Anthropic API 格式（user 消息含 tool_result 块）
            user_assistant_msgs.append({
                "role": "user",
                "content": [
                    {"type": "tool_result", "tool_use_id": tr.tool_call_id, "content": tr.content}
                    for tr in (m.tool_results or [])
                ],
            })
        elif m.tool_calls:
            # 有 tool_calls 的 assistant 消息：只输出 tool_use 块（不含纯文本）
            user_assistant_msgs.append({
                "role": "assistant",
                "content": [{"type": "tool_use", "id": tc.id, "name": tc.name, "input": tc.args}
                            for tc in m.tool_calls],
            })
        else:
            user_assistant_msgs.append({"role": m.role, "content": m.content or ""})

    kwargs = {
        "model": self.model,
        "max_tokens": 4096,
        "messages": user_assistant_msgs,
    }
    if system_parts:
        kwargs["system"] = "\n".join(system_parts)
    if tools:
        kwargs["tools"] = [_to_anthropic_tool(t) for t in tools]

    response = await self._client.messages.create(**kwargs)
    text, tool_calls = _from_anthropic_content(response.content)
    return Message(role="assistant", content=text, tool_calls=tool_calls or None)
```

- [ ] **步骤 2：更新 `src/koda/agent/loop.py` 为完整工具循环**

```python
"""Agent 循环——反复调用 LLM 直到返回纯文本。"""
from koda.llm.types import Message, ToolResult


class AgentLoop:
    def __init__(self, provider, tools, renderer):
        self.provider = provider
        self.tools = tools
        self.renderer = renderer
        self.messages: list[Message] = []

    async def run(self, user_input: str) -> str:
        self.messages.append(Message(role="user", content=user_input))
        while True:
            schemas = self.tools.get_schemas() if self.tools else []
            response = await self.provider.chat(self.messages, schemas)
            self.messages.append(response)

            if not response.tool_calls:
                return response.content or "（无响应）"

            tool_results = []
            for tc in response.tool_calls:
                tool = self.tools.route(tc.name)
                result_text = await tool.execute(**tc.args)
                is_error = "错误" in result_text or "Error" in result_text
                tool_results.append(ToolResult(
                    tool_call_id=tc.id, content=result_text, is_error=is_error
                ))

            self.messages.append(Message(
                role="tool_result",
                tool_results=tool_results,
            ))
```

- [ ] **步骤 3：更新 `src/koda/cli.py` 注册工具**

```python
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

    provider = ClaudeProvider(api_key=config["anthropic_api_key"])
    loop = AgentLoop(provider=provider, tools=tools, renderer=None)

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
        print(f"\n{response}")


if __name__ == "__main__":
    main()
```

- [ ] **步骤 4：编写集成测试**

创建 `tests/test_agent_loop.py`：

```python
from koda.llm.types import Message, ToolCall
from koda.agent.loop import AgentLoop


class FakeProvider:
    """模拟 LLM：先调用工具，再回复文本。"""
    def __init__(self):
        self.call_count = 0

    async def chat(self, messages, tools):
        self.call_count += 1
        if self.call_count == 1:
            return Message(
                role="assistant",
                tool_calls=[ToolCall(id="1", name="cat", args={"text": "hello"})],
            )
        return Message(role="assistant", content="已获取文件，完成。")


class FakeTool:
    name = "cat"
    description = "打印文本"

    async def execute(self, text=""):
        return f"CAT: {text}"


class FakeRegistry:
    def get_schemas(self):
        return [{"name": "cat", "description": "打印文本", "input_schema": {}}]

    def route(self, name):
        return FakeTool()


async def test_agent_loop_调用工具后回复文本():
    provider = FakeProvider()
    tools = FakeRegistry()
    loop = AgentLoop(provider=provider, tools=tools, renderer=None)

    result = await loop.run("cat hello")
    assert result == "已获取文件，完成。"
    assert provider.call_count == 2
    assert len(loop.messages) == 3  # user, assistant(tool_calls), tool_result


async def test_agent_loop_无工具调用时直接返回文本():
    class DirectProvider:
        async def chat(self, messages, tools):
            return Message(role="assistant", content="你好！")

    tools = FakeRegistry()
    loop = AgentLoop(provider=DirectProvider(), tools=tools, renderer=None)
    result = await loop.run("hi")
    assert result == "你好！"
    assert len(loop.messages) == 2  # user, assistant
```

- [ ] **步骤 5：运行全部测试**

执行：`pytest tests/ -v`
预期：全部测试通过

- [ ] **步骤 6：端到端手动烟雾测试**

执行：`python -m koda`（需设置有效的 ANTHROPIC_API_KEY）

输入："读取 src/koda/config.py 的内容，然后在文件末尾添加一行注释 `# smoke test ok`"

预期：
1. Agent 调用 `read_file` 读取 `config.py`
2. Agent 调用 `write_file` 写入修改后的文件
3. Agent 回复确认信息

验证：`tail -1 src/koda/config.py` 输出 `# smoke test ok`

> **注意：** 测试完成后用 `git checkout src/koda/config.py` 恢复文件。

- [ ] **步骤 7：提交**

```bash
git add src/koda/agent/loop.py src/koda/cli.py src/koda/llm/claude.py tests/test_agent_loop.py
git commit -m "feat: 完成 Agent 循环，含工具路由和 Fake Provider 测试"
```

---

## 切片 3："Rich UI"——终端美化

**涉及文件：** 3 个新建，3 个修改。

> **设计要点：**
> - 自建增量 Markdown 渲染器（`_IncRenderer`），逐 token 用正则扫描已闭合格式区间，ANSI + Rich Syntax 实时渲染
> - `chat_stream(on_text)` 通过回调实时输出 token，返回完整 `Message`（含 `tool_calls`），AgentLoop 改动最小
> - 提取 `_build_anthropic_messages()` 消除 `chat()` / `chat_stream()` 的消息组装重复
> - Spinner 用 Rich `Status` 上下文管理器包裹工具执行
> - 保留 Slice 2 的 `is_error` 检测并传递给 renderer（红色/绿色面板）
> - AgentLoop 优先使用 `chat_stream`，无则回退 `chat()`（兼容后续的 ReAct provider）

### 任务 3.1：Rich 渲染器（含 spinner）

**文件：**
- 新建：`src/koda/tui/__init__.py`
- 新建：`src/koda/tui/renderer.py`
- 新建：`tests/test_tui_renderer.py`

- [ ] **步骤 1：编写 `src/koda/tui/__init__.py`**

```python
"""基于 Rich 的终端 UI 渲染。"""
```

- [ ] **步骤 2：编写会失败的测试**

创建 `tests/test_tui_renderer.py`：

```python
"""Rich 渲染器测试。"""
import sys
import io
from koda.tui.renderer import RichRenderer


def test_renderer_初始化创建_console():
    renderer = RichRenderer()
    assert renderer.console is not None


def test_print_markdown_渲染粗体和斜体():
    renderer = RichRenderer()
    with renderer.console.capture() as capture:
        renderer.print_markdown("**粗体** 和 *斜体*")
    output = capture.get()
    assert "粗体" in output


def test_print_markdown_渲染代码块():
    renderer = RichRenderer()
    with renderer.console.capture() as capture:
        renderer.print_markdown("```python\nprint('hello')\n```")
    output = capture.get()
    assert "hello" in output


def test_print_stream_token_写入_stdout():
    renderer = RichRenderer()
    captured = io.StringIO()
    old_stdout = sys.stdout
    sys.stdout = captured
    try:
        renderer.print_stream_token("hello")
        renderer.print_stream_token(" world")
    finally:
        sys.stdout = old_stdout
    assert captured.getvalue() == "hello world"


def test_render_tool_call_显示面板():
    renderer = RichRenderer()
    with renderer.console.capture() as capture:
        renderer.render_tool_call("read_file", {"path": "test.py"})
    output = capture.get()
    assert "read_file" in output
    assert "test.py" in output


def test_render_tool_result_错误用红色():
    renderer = RichRenderer()
    with renderer.console.capture() as capture:
        renderer.render_tool_result("文件不存在", is_error=True)
    output = capture.get()
    assert "文件不存在" in output


def test_render_tool_result_成功用绿色():
    renderer = RichRenderer()
    with renderer.console.capture() as capture:
        renderer.render_tool_result("OK", is_error=False)
    output = capture.get()
    assert "OK" in output


def test_render_status_显示灰色文本():
    renderer = RichRenderer()
    with renderer.console.capture() as capture:
        renderer.render_status("正在处理...")
    output = capture.get()
    assert "正在处理" in output


def test_tool_spinner_上下文管理器():
    renderer = RichRenderer()
    with renderer.tool_spinner("测试中..."):
        result = "完成"
    assert result == "完成"
```

- [ ] **步骤 3：运行测试确认失败**

执行：`pytest tests/test_tui_renderer.py -v`
预期：失败，报 `ModuleNotFoundError`

- [ ] **步骤 4：编写 `src/koda/tui/renderer.py`**

```python
"""基于 Rich 的终端渲染器，用于 Agent 输出。"""
import sys
from contextlib import contextmanager
from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.status import Status


class RichRenderer:
    def __init__(self):
        self.console = Console()

    def print_markdown(self, text: str) -> None:
        """用 Rich Markdown 渲染并打印文本。"""
        self.console.print(Markdown(text))

    def print_stream_token(self, text: str) -> None:
        """打印流式 token 到 stdout 并立即刷新。"""
        sys.stdout.write(text)
        sys.stdout.flush()

    def render_tool_call(self, name: str, args: dict) -> None:
        """显示工具调用面板（工具名 + 参数）。"""
        args_str = ", ".join(f"{k}={v!r}" for k, v in args.items())
        self.console.print(Panel(
            f"[bold cyan]{name}[/bold cyan]({args_str})",
            title="🔧 工具调用",
        ))

    def render_tool_result(self, result: str, is_error: bool = False) -> None:
        """显示工具执行结果面板（绿色成功 / 红色错误）。"""
        style = "red" if is_error else "green"
        preview = result[:200] + ("..." if len(result) > 200 else "")
        self.console.print(Panel(preview, title="📋 工具结果", border_style=style))

    def render_status(self, text: str) -> None:
        """显示灰色状态信息。"""
        self.console.print(f"[dim]{text}[/dim]")

    @contextmanager
    def tool_spinner(self, text: str):
        """工具执行期间的 spinner 上下文管理器。"""
        status = Status(
            f"[bold yellow]⏳ {text}[/bold yellow]",
            spinner="dots",
            console=self.console,
        )
        status.start()
        try:
            yield
        finally:
            status.stop()
```

- [ ] **步骤 5：运行测试确认通过**

执行：`pytest tests/test_tui_renderer.py -v`
预期：9 PASS

- [ ] **步骤 6：提交**

```bash
git add src/koda/tui/__init__.py src/koda/tui/renderer.py tests/test_tui_renderer.py
git commit -m "feat: 添加 Rich 渲染器，含 spinner、流式 token、面板和 Markdown"
```

### 任务 3.2：流式输出 + 接入 Agent 循环

**文件：**
- 修改：`src/koda/llm/claude.py`（提取辅助函数 + 增加 `chat_stream`）
- 修改：`src/koda/agent/loop.py`（接入渲染器 + 流式）
- 修改：`src/koda/cli.py`（创建 RichRenderer，适配输出）
- 新建：`tests/test_streaming.py`

- [ ] **步骤 1：重构 `src/koda/llm/claude.py`——提取公共方法 + 添加 `chat_stream`**

> **注意：** 不要替换整个文件。在现有 import 后添加 `import json`，提取 `_build_anthropic_messages()`，重构 `chat()` 使用它，然后添加 `chat_stream()`。

在现有 `_to_anthropic_tool` 之后、`ClaudeProvider` 类之前，插入：

```python
def _build_anthropic_messages(messages: list[Message]) -> tuple[list[str], list[dict]]:
    """将内部 Message 列表转换为 Anthropic API 格式。
    返回 (system_parts, user_assistant_msgs)。"""
    system_parts = []
    user_assistant_msgs = []
    for m in messages:
        if m.role == "system":
            system_parts.append(m.content or "")
        elif m.role == "tool_result":
            user_assistant_msgs.append({
                "role": "user",
                "content": [
                    {"type": "tool_result", "tool_use_id": tr.tool_call_id, "content": tr.content}
                    for tr in (m.tool_results or [])
                ],
            })
        elif m.tool_calls:
            user_assistant_msgs.append({
                "role": "assistant",
                "content": [
                    {"type": "tool_use", "id": tc.id, "name": tc.name, "input": tc.args}
                    for tc in m.tool_calls
                ],
            })
        else:
            user_assistant_msgs.append({"role": m.role, "content": m.content or ""})
    return system_parts, user_assistant_msgs
```

然后重构 `chat()` 方法，将其消息组装逻辑替换为调用 `_build_anthropic_messages()`：

```python
async def chat(self, messages: list[Message], tools: list[dict]) -> Message:
    system_parts, user_assistant_msgs = _build_anthropic_messages(messages)

    kwargs = {
        "model": self.model,
        "max_tokens": 4096,
        "messages": user_assistant_msgs,
    }
    if system_parts:
        kwargs["system"] = "\n".join(system_parts)
    if tools:
        kwargs["tools"] = [_to_anthropic_tool(t) for t in tools]

    response = await self._client.messages.create(**kwargs)
    text, tool_calls = _from_anthropic_content(response.content)
    return Message(role="assistant", content=text, tool_calls=tool_calls or None)
```

在 `chat()` 方法之后添加 `chat_stream()`：

```python
async def chat_stream(self, messages: list[Message], tools: list[dict], on_text=None) -> Message:
    """流式 chat。每收到 text token 调用 on_text(token)，返回完整 Message。
    
    处理所有 Anthropic 流式事件类型：
    - text_delta → 调用 on_text 回调
    - input_json_delta → 累积 tool_use 参数 JSON
    - content_block_start (tool_use) → 记录 tool_use id 和 name
    """
    system_parts, user_assistant_msgs = _build_anthropic_messages(messages)

    kwargs = {
        "model": self.model,
        "max_tokens": 4096,
        "messages": user_assistant_msgs,
    }
    if system_parts:
        kwargs["system"] = "\n".join(system_parts)
    if tools:
        kwargs["tools"] = [_to_anthropic_tool(t) for t in tools]

    text_parts = []
    tool_uses = {}  # index → {id, name, args_json}

    async with self._client.messages.stream(**kwargs) as stream:
        async for event in stream:
            if event.type == "content_block_start":
                block = event.content_block
                if block.type == "tool_use":
                    tool_uses[event.index] = {
                        "id": block.id,
                        "name": block.name,
                        "args_json": "",
                    }
            elif event.type == "content_block_delta":
                delta = event.delta
                if delta.type == "text_delta":
                    text_parts.append(delta.text)
                    if on_text:
                        on_text(delta.text)
                elif delta.type == "input_json_delta":
                    if event.index in tool_uses:
                        tool_uses[event.index]["args_json"] += delta.partial_json

    # 从累积的 JSON 构建 ToolCall 列表
    tool_calls = []
    for td in tool_uses.values():
        try:
            args = json.loads(td["args_json"])
        except json.JSONDecodeError:
            args = {}
        tool_calls.append(ToolCall(id=td["id"], name=td["name"], args=args))

    text = "".join(text_parts) or None
    return Message(role="assistant", content=text, tool_calls=tool_calls or None)
```

在文件顶部 import 区域添加 `import json`。

- [ ] **步骤 2：更新 `src/koda/agent/loop.py`——接入渲染器 + 流式**

```python
"""Agent 循环——反复调用 LLM 直到返回纯文本。"""
from koda.llm.types import Message, ToolResult


class AgentLoop:
    def __init__(self, provider, tools, renderer):
        self.provider = provider
        self.tools = tools
        self.renderer = renderer
        self.messages: list[Message] = []

    async def run(self, user_input: str) -> str:
        self.messages.append(Message(role="user", content=user_input))
        while True:
            schemas = self.tools.get_schemas() if self.tools else []
            response = await self._get_response(schemas)
            self.messages.append(response)

            if not response.tool_calls:
                return response.content or "（无响应）"

            tool_results = []
            for tc in response.tool_calls:
                tool_results.append(await self._execute_tool(tc))

            self.messages.append(Message(role="tool_result", tool_results=tool_results))

    async def _get_response(self, schemas):
        """获取 LLM 响应，优先使用流式输出。"""
        if hasattr(self.provider, 'chat_stream') and self.renderer:
            def on_text(token):
                self.renderer.print_stream_token(token)
            return await self.provider.chat_stream(self.messages, schemas, on_text=on_text)
        return await self.provider.chat(self.messages, schemas)

    async def _execute_tool(self, tc):
        """执行单个工具调用，含 UI 反馈和错误边界。"""
        if self.renderer:
            self.renderer.render_tool_call(tc.name, tc.args)
        try:
            tool = self.tools.route(tc.name)
            if self.renderer:
                with self.renderer.tool_spinner(f"{tc.name} 执行中..."):
                    result_text = await tool.execute(**tc.args)
            else:
                result_text = await tool.execute(**tc.args)
        except Exception as e:
            result_text = f"错误: {e}"
        is_error = "错误" in result_text or "Error" in result_text
        if self.renderer:
            self.renderer.render_tool_result(result_text, is_error=is_error)
        return ToolResult(tool_call_id=tc.id, content=result_text, is_error=is_error)
```

> **与 Slice 2 的关键差异：**
> - `_get_response()` 检测 `hasattr(provider, 'chat_stream')`，有则流式 + 回调，无则用 `chat()`
> - `_execute_tool()` 提取为独立方法，含 spinner + 错误边界 + `is_error` 检测
> - `is_error` 保留且传给 `render_tool_result(result_text, is_error=is_error)`

- [ ] **步骤 3：更新 `src/koda/cli.py`——传入 RichRenderer**

修改 `cli.py`，在 `AgentLoop` 构造前创建 `RichRenderer`，并适配输出逻辑：

```python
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
```

- [ ] **步骤 4：编写流式输出测试**

创建 `tests/test_streaming.py`：

```python
"""流式输出和 AgentLoop 集成测试。"""
from koda.llm.types import Message, ToolCall
from koda.agent.loop import AgentLoop


class FakeStreamingProvider:
    """模拟流式 LLM：先返回 tool_call，再返回纯文本。"""
    def __init__(self):
        self.call_count = 0
        self.stream_calls = []

    async def chat_stream(self, messages, tools, on_text=None):
        self.stream_calls.append(messages)
        self.call_count += 1
        if self.call_count == 1:
            if on_text:
                on_text("让我查一下...")
            return Message(
                role="assistant",
                content="让我查一下...",
                tool_calls=[ToolCall(id="1", name="cat", args={"text": "hello"})],
            )
        if on_text:
            on_text("已获取文件，完成。")
        return Message(role="assistant", content="已获取文件，完成。")


class FakeTool:
    name = "cat"
    description = "打印文本"
    async def execute(self, text=""):
        return f"CAT: {text}"


class FakeRegistry:
    def get_schemas(self):
        return [{"name": "cat", "description": "打印文本", "input_schema": {}}]
    def route(self, name):
        return FakeTool()


class FakeRenderer:
    """记录所有渲染调用，不做实际输出。"""
    def __init__(self):
        self.stream_tokens = []
        self.tool_calls = []
        self.tool_results = []

    def print_stream_token(self, text: str):
        self.stream_tokens.append(text)

    def render_tool_call(self, name: str, args: dict):
        self.tool_calls.append((name, args))

    def render_tool_result(self, result: str, is_error: bool = False):
        self.tool_results.append((result, is_error))

    def render_status(self, text: str):
        pass

    def tool_spinner(self, text: str):
        from contextlib import nullcontext
        return nullcontext()


async def test_agent_loop_流式调用工具后返回文本():
    provider = FakeStreamingProvider()
    tools = FakeRegistry()
    renderer = FakeRenderer()
    loop = AgentLoop(provider=provider, tools=tools, renderer=renderer)

    result = await loop.run("cat hello")
    assert result == "已获取文件，完成。"
    assert provider.call_count == 2
    assert len(loop.messages) == 4  # user, assistant(tool_calls), tool_result, assistant(final)
    # 验证流式 token 被正确传递
    assert "让我查一下..." in "".join(renderer.stream_tokens)
    assert "已获取文件" in "".join(renderer.stream_tokens)
    # 验证工具调用被渲染
    assert len(renderer.tool_calls) == 1
    assert renderer.tool_calls[0][0] == "cat"
    # 验证工具结果被渲染
    assert len(renderer.tool_results) == 1
    assert "CAT: hello" in renderer.tool_results[0][0]


async def test_agent_loop_无流式时回退_chat():
    """当 provider 没有 chat_stream 时，回退到 chat()。"""

    class PlainProvider:
        async def chat(self, messages, tools):
            return Message(role="assistant", content="你好！")

    class PlainTools:
        def get_schemas(self):
            return []
        def route(self, name):
            raise KeyError(name)

    loop = AgentLoop(PlainProvider(), PlainTools(), renderer=None)
    result = await loop.run("hi")
    assert result == "你好！"
    assert len(loop.messages) == 2  # user, assistant


async def test_agent_loop_流式纯文本无工具调用():
    """流式输出纯文本（无 tool call），直接返回。"""

    class TextOnlyStreamingProvider:
        async def chat_stream(self, messages, tools, on_text=None):
            if on_text:
                on_text("今天天气不错。")
            return Message(role="assistant", content="今天天气不错。")

    class NoopTools:
        def get_schemas(self):
            return []
        def route(self, name):
            raise KeyError(name)

    renderer = FakeRenderer()
    loop = AgentLoop(TextOnlyStreamingProvider(), NoopTools(), renderer=renderer)
    result = await loop.run("天气怎么样？")
    assert result == "今天天气不错。"
    assert "今天天气不错。" in "".join(renderer.stream_tokens)


async def test_execute_tool_错误边界():
    """工具抛出异常时，is_error=True 传递给 renderer。"""

    class CrashProvider:
        async def chat_stream(self, messages, tools, on_text=None):
            return Message(
                role="assistant",
                tool_calls=[ToolCall(id="e1", name="crash", args={})],
            )

    class CrashTool:
        name = "crash"
        description = "会崩溃的工具"
        async def execute(self):
            raise RuntimeError("工具崩溃了")

    class CrashRegistry:
        def get_schemas(self):
            return [{"name": "crash", "description": "...", "input_schema": {}}]
        def route(self, name):
            return CrashTool()

    renderer = FakeRenderer()
    loop = AgentLoop(CrashProvider(), CrashRegistry(), renderer=renderer)
    result = await loop.run("crash it")
    # Agent 应该优雅处理错误，消息不丢
    assert len(renderer.tool_results) == 1
    assert renderer.tool_results[0][1] is True  # is_error=True
```

- [ ] **步骤 5：运行全部测试**

执行：`pytest tests/ -v`
预期：Slice 1+2 的旧测试继续通过，新增 4 个 streaming 测试 + 9 个 renderer 测试全部通过。

- [ ] **步骤 6：端到端手动烟雾测试**

执行：`python -m koda`（需设置有效的 ANTHROPIC_API_KEY）

输入："读取 src/koda/config.py 的内容"

预期：
1. 看到 `🔧 工具调用` 面板显示 `read_file(path='src/koda/config.py')`
2. 看到 `⏳ read_file 执行中...` spinner
3. 看到 `📋 工具结果` 面板显示文件内容
4. LLM 文本回复**逐字流式输出**（不是一次性打印）
5. 输入 `quit` 正常退出

- [ ] **步骤 7：提交**

```bash
git add src/koda/llm/claude.py src/koda/agent/loop.py src/koda/cli.py tests/test_streaming.py
git commit -m "feat: 添加流式输出，将 Rich 渲染器接入 Agent 循环，含 spinner"
```

---

## 切片 4："Multi-Provider"——多 LLM 支持

**涉及文件：** 4 个新建，2 个修改。

### 任务 4.1：OpenAI 适配器

**文件：**
- 新建：`src/koda/llm/openai.py`
- 新建：`tests/test_llm_openai.py`

- [ ] **步骤 1：编写会失败的测试**

创建 `tests/test_llm_openai.py`：

```python
from koda.llm.openai import OpenAIProvider
from koda.llm.types import Message, ToolCall, ToolResult


def test_openai_provider_初始化():
    provider = OpenAIProvider(api_key="sk-test", base_url="https://api.openai.com/v1")
    assert provider.api_key == "sk-test"


def test_to_openai_messages_转换_tool_calls():
    from koda.llm.openai import _to_openai_messages
    msgs = [
        Message(role="user", content="hi"),
        Message(role="assistant", content=None, tool_calls=[
            ToolCall(id="abc", name="read_file", args={"path": "test.py"})
        ]),
        Message(role="tool_result", tool_results=[
            ToolResult(tool_call_id="abc", content="文件内容")
        ]),
    ]
    result = _to_openai_messages(msgs)
    assert len(result) == 3


def test_from_openai_response_解析_tool_calls():
    from koda.llm.openai import _from_openai_response
    msg = type("FakeMsg", (), {
        "content": "Hello",
        "tool_calls": [
            type("FakeTC", (), {
                "id": "t1",
                "function": type("FakeFunc", (), {"name": "read", "arguments": '{"path": "x"}'})(),
            })()
        ],
    })()
    result = _from_openai_response(msg)
    assert result.role == "assistant"
    assert result.content == "Hello"
    assert len(result.tool_calls) == 1
    assert result.tool_calls[0].name == "read"
```

- [ ] **步骤 2：运行测试确认失败**

执行：`pytest tests/test_llm_openai.py -v`
预期：失败

- [ ] **步骤 3：编写 `src/koda/llm/openai.py`**

```python
"""OpenAI provider 适配器。"""
import json
from openai import AsyncOpenAI
from koda.llm.base import AbstractProvider
from koda.llm.types import Message, ToolCall


def _to_openai_messages(messages: list[Message]) -> list[dict]:
    result = []
    for m in messages:
        if m.role == "system":
            result.append({"role": "system", "content": m.content or ""})
        elif m.role == "tool_result":
            for tr in (m.tool_results or []):
                result.append({
                    "role": "tool",
                    "tool_call_id": tr.tool_call_id,
                    "content": tr.content,
                })
        elif m.role == "assistant" and m.tool_calls:
            result.append({
                "role": "assistant",
                "content": m.content,
                "tool_calls": [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {"name": tc.name, "arguments": json.dumps(tc.args)},
                    }
                    for tc in m.tool_calls
                ],
            })
        else:
            result.append({"role": m.role, "content": m.content or ""})
    return result


def _to_openai_tools(tools: list[dict]) -> list[dict]:
    return [
        {
            "type": "function",
            "function": {
                "name": t["name"],
                "description": t["description"],
                "parameters": t["input_schema"],
            },
        }
        for t in tools
    ]


def _from_openai_response(response) -> Message:
    choice = response.choices[0]
    msg = choice.message
    tool_calls = None
    if msg.tool_calls:
        tool_calls = [
            ToolCall(
                id=tc.id,
                name=tc.function.name,
                args=json.loads(tc.function.arguments),
            )
            for tc in msg.tool_calls
        ]
    return Message(role="assistant", content=msg.content, tool_calls=tool_calls)


class OpenAIProvider(AbstractProvider):
    def __init__(self, api_key: str, base_url: str = "https://api.openai.com/v1", model: str = "gpt-4o"):
        self.api_key = api_key
        self.model = model
        self._client = AsyncOpenAI(api_key=api_key, base_url=base_url)

    async def chat(self, messages: list[Message], tools: list[dict]) -> Message:
        kwargs = {
            "model": self.model,
            "messages": _to_openai_messages(messages),
        }
        if tools:
            kwargs["tools"] = _to_openai_tools(tools)

        response = await self._client.chat.completions.create(**kwargs)
        return _from_openai_response(response)
```

- [ ] **步骤 4：运行测试确认通过**

执行：`pytest tests/test_llm_openai.py -v`
预期：3 PASS

- [ ] **步骤 5：提交**

```bash
git add src/koda/llm/openai.py tests/test_llm_openai.py
git commit -m "feat: 添加 OpenAI provider 适配器"
```

> **注：** 本任务只实现非流式 `chat()`。Slice 3 的 AgentLoop 会检测到 OpenAI provider 没有 `chat_stream` 方法并自动回退到 `chat()`，功能完整但切到 OpenAI/local 时不会逐 token 显示。如需体验一致，可在本切片完成后追加 `OpenAIProvider.chat_stream()`。

### 任务 4.2：ReAct 回退适配器

**文件：**
- 新建：`src/koda/llm/react.py`
- 新建：`tests/test_llm_react.py`

- [ ] **步骤 1：编写 `src/koda/llm/react.py`**

```python
"""ReAct 模式适配器，给不支持原生 tool calling 的模型用。

注入 system prompt，教模型用以下格式输出工具调用：
<tool_call>{"name": "...", "args": {...}}</tool_call>
"""
import json
import re
from koda.llm.base import AbstractProvider
from koda.llm.types import Message, ToolCall

REACT_SYSTEM_PROMPT = """\
你可以使用工具。要调用工具，请严格按以下格式输出：

<tool_call>
{"name": "工具名", "args": {"参数1": "值1"}}
</tool_call>

工具执行结果会返回给你。继续直到任务完成。

可用工具及其参数 schema："""


class ReActProvider(AbstractProvider):
    """包装任何无原生 tool calling 的 provider，加入 ReAct 提示。"""

    def __init__(self, inner_provider: AbstractProvider):
        self._inner = inner_provider

    async def chat(self, messages: list[Message], tools: list[dict]) -> Message:
        system_msg = REACT_SYSTEM_PROMPT
        if tools:
            tool_descs = "\n\n".join(
                f"- {t['name']}: {t['description']}\n  参数 schema: {json.dumps(t['input_schema'], ensure_ascii=False)}"
                for t in tools
            )
            system_msg += f"\n\n{tool_descs}"

        augmented = [Message(role="system", content=system_msg)] + messages
        response = await self._inner.chat(augmented, tools=[])

        text = response.content or ""
        tool_calls = _parse_tool_calls(text)

        if tool_calls:
            clean_text = _remove_tool_call_blocks(text)
            return Message(role="assistant", content=clean_text.strip() or None, tool_calls=tool_calls)
        return response


def _parse_tool_calls(text: str) -> list[ToolCall]:
    pattern = r"<tool_call>\s*(.*?)\s*</tool_call>"
    matches = re.findall(pattern, text, re.DOTALL)
    result = []
    for i, m in enumerate(matches):
        try:
            data = json.loads(m)
            result.append(ToolCall(
                id=f"react_{i}",
                name=data["name"],
                args=data.get("args", {}),
            ))
        except json.JSONDecodeError:
            continue
    return result


def _remove_tool_call_blocks(text: str) -> str:
    return re.sub(r"<tool_call>.*?</tool_call>", "", text, flags=re.DOTALL)
```

- [ ] **步骤 2：编写测试**

创建 `tests/test_llm_react.py`：

```python
from koda.llm.react import _parse_tool_calls, _remove_tool_call_blocks


def test_parse_tool_calls_从文本中提取():
    text = """让我读一下文件。
<tool_call>
{"name": "read_file", "args": {"path": "main.py"}}
</tool_call>"""
    calls = _parse_tool_calls(text)
    assert len(calls) == 1
    assert calls[0].name == "read_file"
    assert calls[0].args == {"path": "main.py"}


def test_parse_tool_calls_无调用时返回空列表():
    calls = _parse_tool_calls("只是一段文本，没有工具调用。")
    assert calls == []


def test_remove_tool_call_blocks_去除_xml_块():
    text = """前面
<tool_call>
{"name": "x", "args": {}}
</tool_call>
后面"""
    result = _remove_tool_call_blocks(text)
    assert "前面" in result
    assert "后面" in result
    assert "tool_call" not in result
```

- [ ] **步骤 3：运行测试确认通过**

执行：`pytest tests/test_llm_react.py -v`
预期：3 PASS

- [ ] **步骤 4：提交**

```bash
git add src/koda/llm/react.py tests/test_llm_react.py
git commit -m "feat: 添加 ReAct 回退适配器，用于无原生 tool calling 的模型"
```

### 任务 4.3：CLI Provider 切换

**文件：**
- 修改：`src/koda/cli.py`
- 修改：`src/koda/config.py`

- [ ] **步骤 1：更新 `src/koda/config.py` 支持多 provider**

```python
"""从 .env 和环境变量加载配置。"""
import os
from dotenv import load_dotenv


def load_config() -> dict:
    load_dotenv()
    return {
        "anthropic_api_key": os.getenv("ANTHROPIC_API_KEY", ""),
        "anthropic_base_url": os.getenv("ANTHROPIC_BASE_URL", ""),
        "openai_api_key": os.getenv("OPENAI_API_KEY", ""),
        "openai_base_url": os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1"),
        "provider": os.getenv("KODA_PROVIDER", "claude"),
        "model": os.getenv("KODA_MODEL", ""),
    }
```

- [ ] **步骤 2：更新 `src/koda/cli.py` 支持 provider 选择**

```python
"""CLI 入口点，argparse 实现。"""
import argparse
import asyncio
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
from koda.tui.renderer import RichRenderer


def create_provider(config: dict):
    provider_name = config["provider"]
    if provider_name == "openai":
        return OpenAIProvider(
            api_key=config["openai_api_key"],
            base_url=config["openai_base_url"],
            model=config["model"] or "gpt-4o",
        )
    elif provider_name == "local":
        from koda.llm.openai import OpenAIProvider
        inner = OpenAIProvider(
            api_key=config["openai_api_key"] or "not-needed",
            base_url=config["openai_base_url"],
            model=config["model"] or "llama-3",
        )
        return ReActProvider(inner)
    else:
        return ClaudeProvider(
            api_key=config["anthropic_api_key"],
            base_url=config.get("anthropic_base_url", ""),
            model=config.get("model", "claude-3-5-sonnet-20241022"),
        )


def main() -> None:
    parser = argparse.ArgumentParser(prog="koda", description="Koda2 AI Coding Agent")
    parser.add_argument("--provider", choices=["claude", "openai", "local"], help="选择 LLM provider")
    parser.add_argument("--model", help="模型名称覆盖")
    args = parser.parse_args()

    config = load_config()
    if args.provider:
        config["provider"] = args.provider
    if args.model:
        config["model"] = args.model

    provider_name = config["provider"]
    if provider_name == "claude" and not config["anthropic_api_key"]:
        print("错误：请在 .env 或环境变量中设置 ANTHROPIC_API_KEY。")
        return
    if provider_name == "openai" and not config["openai_api_key"]:
        print("错误：请在 .env 或环境变量中设置 OPENAI_API_KEY。")
        return

    tools = ToolRegistry()
    tools.register(ReadFileTool())
    tools.register(WriteFileTool())
    tools.register(ExecuteTool())
    tools.register(SearchTool())

    provider = create_provider(config)
    renderer = RichRenderer()
    loop = AgentLoop(provider=provider, tools=tools, renderer=renderer)

    print(f"Koda2 ({provider_name}) 就绪。输入 'quit' 退出。")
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
        # 流式输出已实时打印 token，非流式路径由下方输出
        if response:
            print(f"\n{response}")
        else:
            print()


if __name__ == "__main__":
    main()
```

- [ ] **步骤 3：测试 provider 切换**

执行：`python -m koda --help`
预期：显示 `--provider` 和 `--model` 选项。

执行：`python -m koda --provider openai`（需设置 key）
预期：连接 OpenAI。

- [ ] **步骤 4：提交**

```bash
git add src/koda/cli.py src/koda/config.py
git commit -m "feat: 添加 --provider claude/openai/local 切换支持"
```

---

## 切片 5："Sub-Agent"——多 Agent 编排

**涉及文件：** 2 个新建，1 个修改。

> **设计要点（本次修订新增）：**
> - **工具子集隔离**：子 Agent 默认**不**继承 `spawn_agent` 自身（防止子→孙无限递归），通过 `allowed_tools` 白名单配置可用工具子集。设计文档要求的"可配置可用工具子集"在此落实。
> - **renderer 隔离**：并行执行时多个子 Agent 共享同一个 `stdout`/`Console` 会交错。子 Agent 用**独立的静默 renderer**（`SilentRenderer`），结果回传主 Agent 后由主 Agent 统一渲染，避免 token/面板交错。
> - **CLI 接入**：本切片即注册 `SpawnAgentTool`，使 `python -m koda` 里主 Agent 真的能用它——满足切片验证标准"主 Agent 分派两个子任务并行完成"，不推迟到切片 6。
> - **保留**：子 Agent 独立 message history（`AgentLoop` 自带）、共享同一 provider、共享 ToolRegistry 实例（仅过滤可见子集）。

### 任务 5.1：子 Agent 生成工具（含工具子集隔离 + CLI 接入）

**文件：**
- 新建：`src/koda/agent/sub_agent.py`
- 新建：`src/koda/tools/spawn_agent.py`
- 修改：`src/koda/cli.py`
- 新建：`tests/test_sub_agent.py`

- [ ] **步骤 1：编写 `src/koda/agent/sub_agent.py`**

```python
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
```

- [ ] **步骤 2：编写 `src/koda/tools/spawn_agent.py`**

```python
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
```

> **关键点：** 子 Agent 永远以 `renderer=None` 运行，避免与主 Agent 的 `stdout` 交错。主 Agent 在 `_execute_tool` 里已经会 `render_tool_call` / `render_tool_result`，子 Agent 的最终文本结果会作为 `SpawnAgentTool` 的返回值被主 Agent 渲染——无需子 Agent 自己打印。

- [ ] **步骤 3：修改 `src/koda/cli.py` 注册 `SpawnAgentTool`**

在现有 `import` 区追加，并在工具注册块加入 `SpawnAgentTool`：

```python
# import 区追加：
from koda.tools.spawn_agent import SpawnAgentTool

# main() 内，tools 注册块改为：
    tools = ToolRegistry()
    tools.register(ReadFileTool())
    tools.register(WriteFileTool())
    tools.register(ExecuteTool())
    tools.register(SearchTool())
    tools.register(SpawnAgentTool(provider=None, tools=tools, renderer=renderer))
    # 注意：provider 稍后在 create_provider 后回填，见下

# 由于 SpawnAgentTool 需要 provider，而 provider 在 tools 之后创建，
# 把 tools 注册移到 provider 创建之后，或创建后回填。
```

为避免循环依赖与顺序问题，推荐调整 `main()` 顺序：**先建 provider，再建 tools（传入 provider）**：

```python
    provider = create_provider(config)
    if provider is None:
        return

    renderer = RichRenderer()
    tools = ToolRegistry()
    tools.register(ReadFileTool())
    tools.register(WriteFileTool())
    tools.register(ExecuteTool())
    tools.register(SearchTool())
    tools.register(SpawnAgentTool(provider=provider, tools=tools, renderer=renderer))

    loop = AgentLoop(provider=provider, tools=tools, renderer=renderer)
```

> 这样 `SpawnAgentTool` 在创建时拿到真实 provider，子 Agent 用同一 provider。

- [ ] **步骤 4：编写子 Agent 测试**

创建 `tests/test_sub_agent.py`：

```python
from koda.agent.sub_agent import run_sub_agent, _make_sub_tools
from koda.tools.base import ToolRegistry
from koda.llm.types import Message, ToolCall


class TwoStepProvider:
    """模拟子 Agent：第一轮调用工具，第二轮回复文本。"""
    def __init__(self):
        self.calls = 0

    async def chat(self, messages, tools):
        self.calls += 1
        if self.calls == 1:
            return Message(
                role="assistant",
                tool_calls=[ToolCall(id="1", name="echo", args={"text": "hi"})],
            )
        return Message(role="assistant", content="子 Agent 完成。")


class EchoTool:
    name = "echo"
    description = "回显"
    parameters = {"type": "object", "properties": {"text": {"type": "string"}}}

    async def execute(self, text=""):
        return f"ECHO: {text}"


def _registry_with_echo():
    r = ToolRegistry()
    r.register(EchoTool())
    return r


async def test_run_sub_agent_走完工具循环():
    """子 Agent 内部完成 工具调用→执行→再回复 的两轮循环。"""
    provider = TwoStepProvider()
    tools = _registry_with_echo()
    result = await run_sub_agent("做任务", provider, tools, renderer=None)
    assert result == "子 Agent 完成。"
    assert provider.calls == 2  # 第一轮 tool_call，第二轮纯文本


def test_make_sub_tools_默认排除_spawn_agent():
    """即便父注册表含 spawn_agent，子工具集也应排除它（防递归）。"""
    class FakeSpawn:
        name = "spawn_agent"
        description = "x"
        parameters = {"type": "object", "properties": {}}
        async def execute(self, **kw): return ""

    parent = ToolRegistry()
    parent.register(EchoTool())
    parent.register(FakeSpawn())

    sub = _make_sub_tools(parent, allowed=None)
    schemas = sub.get_schemas()
    names = [s["name"] for s in schemas]
    assert "echo" in names
    assert "spawn_agent" not in names


def test_make_sub_tools_白名单进一步收窄():
    class Other:
        name = "other"
        description = "x"
        parameters = {"type": "object", "properties": {}}
        async def execute(self, **kw): return ""

    parent = ToolRegistry()
    parent.register(EchoTool())
    parent.register(Other())

    sub = _make_sub_tools(parent, allowed=["echo"])
    names = [s["name"] for s in sub.get_schemas()]
    assert names == ["echo"]
```

- [ ] **步骤 5：运行测试确认通过**

执行：`pytest tests/test_sub_agent.py -v`
预期：3 PASS（工具循环 + 防递归过滤 + 白名单收窄）

- [ ] **步骤 6：端到端手动烟雾测试**

执行：`python -m koda`（需设置有效的 ANTHROPIC_API_KEY）

输入："请用 spawn_agent 工具，让子 Agent 读取 src/koda/config.py 并总结它的作用"

预期：
1. 主 Agent 调用 `spawn_agent(task="...")`
2. 子 Agent 内部静默调用 `read_file` 读取文件
3. 子 Agent 返回总结文本
4. 主 Agent 把子 Agent 结果作为 `spawn_agent` 工具结果渲染，并最终给出回复

验证：`/help` 无此命令属正常（本切片未加）；`quit` 正常退出。

- [ ] **步骤 7：提交**

```bash
git add src/koda/agent/sub_agent.py src/koda/tools/spawn_agent.py src/koda/cli.py tests/test_sub_agent.py
git commit -m "feat: 添加子 Agent 生成工具（工具子集隔离 + CLI 接入）"
```

### 任务 5.2：并行子 Agent 执行（含 renderer 隔离）

**文件：**
- 修改：`src/koda/tools/spawn_agent.py`
- 新建：`tests/test_spawn_agent.py`

- [ ] **步骤 1：更新 `SpawnAgentTool` 支持 `tasks` 并行**

```python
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

    def __init__(self, provider, tools, renderer):
        self._provider = provider
        self._tools = tools
        self._renderer = renderer

    async def execute(self, task: str = "", tasks: list[str] | None = None) -> str:
        from koda.agent.sub_agent import run_sub_agent

        task_list = tasks if tasks else [task] if task else []
        if not task_list:
            return "错误：请提供 'task' 或 'tasks' 参数。"

        if len(task_list) == 1:
            return await run_sub_agent(
                task_list[0], self._provider, self._tools,
                renderer=None, allowed_tools=None,
            )

        # 并行执行：各子 Agent 静默运行，避免输出交错。
        coros = [
            run_sub_agent(t, self._provider, self._tools,
                          renderer=None, allowed_tools=None)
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
```

> **与 5.1 单任务版的差异：** 仅扩展 `tasks` 数组路径；renderer 始终为 `None`（单任务和并行一致），由主 Agent 统一渲染。

- [ ] **步骤 2：编写并行测试**

创建 `tests/test_spawn_agent.py`：

```python
from koda.tools.spawn_agent import SpawnAgentTool
from koda.tools.base import ToolRegistry
from koda.llm.types import Message


class EchoContentProvider:
    """把用户输入原样回显，模拟子 Agent 完成任务。"""
    async def chat(self, messages, tools):
        last = messages[-1].content or ""
        return Message(role="assistant", content=f"完成: {last}")


class FakeRegistry:
    def get_schemas(self):
        return []
    def route(self, name):
        raise KeyError(name)


async def test_spawn_agent_单个任务():
    tool = SpawnAgentTool(EchoContentProvider(), FakeRegistry(), None)
    result = await tool.execute(task="修复 bug")
    assert "完成" in result


async def test_spawn_agent_并行多任务():
    tool = SpawnAgentTool(EchoContentProvider(), FakeRegistry(), None)
    result = await tool.execute(tasks=["任务 A", "任务 B", "任务 C"])
    assert "子 Agent 1" in result
    assert "子 Agent 2" in result
    assert "子 Agent 3" in result
    assert "完成: 任务 A" in result
    assert "完成: 任务 B" in result


async def test_spawn_agent_并行子_agent_不持有_spawn_agent():
    """并行子 Agent 的工具集必须不含 spawn_agent（防子→孙递归）。"""
    class CaptureSchemasProvider:
        def __init__(self):
            self.seen_names = []
        async def chat(self, messages, tools):
            self.seen_names = [t["name"] for t in tools]
            return Message(role="assistant", content="ok")

    class FakeSpawnTool:
        name = "spawn_agent"
        description = "x"
        parameters = {"type": "object", "properties": {}}
        async def execute(self, **kw): return ""

    class SafeTool:
        name = "read_file"
        description = "x"
        parameters = {"type": "object", "properties": {}}
        async def execute(self, **kw): return ""

    reg = ToolRegistry()
    reg.register(SafeTool())
    reg.register(FakeSpawnTool())

    cap = CaptureSchemasProvider()
    tool = SpawnAgentTool(cap, reg, None)
    await tool.execute(tasks=["t1", "t2"])
    # 并行执行时每个子 Agent 看到的工具都不应含 spawn_agent
    assert "spawn_agent" not in cap.seen_names
    assert "read_file" in cap.seen_names


async def test_spawn_agent_无参数时返回错误():
    tool = SpawnAgentTool(EchoContentProvider(), FakeRegistry(), None)
    result = await tool.execute()
    assert "错误" in result
```

- [ ] **步骤 3：运行测试确认通过**

执行：`pytest tests/test_spawn_agent.py -v`
预期：4 PASS

- [ ] **步骤 4：端到端手动烟雾测试（满足切片验证标准）**

执行：`python -m koda`（需设置有效的 ANTHROPIC_API_KEY）

输入："请用 spawn_agent 工具并行完成两个独立子任务：1) 统计 src/koda 目录下 .py 文件数量；2) 读取 pyproject.toml 并告诉我项目名。"

预期：
1. 主 Agent 调用 `spawn_agent(tasks=["...", "..."])`
2. 两个子 Agent **并行**执行（终端不出现交错——子 Agent 静默）
3. 主 Agent 收到形如 `[子 Agent 1] ... [子 Agent 2] ...` 的汇总结果
4. 主 Agent 基于汇总给出最终回复

验证：这正是设计文档 slice 5 验证标准"主 Agent 分派两个子任务并行完成"。

- [ ] **步骤 5：提交**

```bash
git add src/koda/tools/spawn_agent.py tests/test_spawn_agent.py
git commit -m "feat: 添加并行子 Agent 执行，子 Agent 静默运行避免输出交错"
```

---

## 切片 6："Polish"——生产级打磨

**涉及文件：** 2 个新建，4 个修改。

### 任务 6.1：会话历史管理

**文件：**
- 修改：`src/koda/agent/loop.py`

- [ ] **步骤 1：给 AgentLoop 添加上下文窗口截断**

```python
"""Agent 循环——反复调用 LLM 直到返回纯文本。"""
from koda.llm.types import Message, ToolResult


class AgentLoop:
    MAX_MESSAGES = 100

    def __init__(self, provider, tools, renderer):
        self.provider = provider
        self.tools = tools
        self.renderer = renderer
        self.messages: list[Message] = []

    async def run(self, user_input: str) -> str:
        self.messages.append(Message(role="user", content=user_input))
        self._truncate_history()

        while True:
            schemas = self.tools.get_schemas() if self.tools else []
            response = await self.provider.chat(self.messages, schemas)
            self.messages.append(response)

            if not response.tool_calls:
                return response.content or "（无响应）"

            tool_results = []
            for tc in response.tool_calls:
                if self.renderer:
                    self.renderer.render_tool_call(tc.name, tc.args)
                try:
                    tool = self.tools.route(tc.name)
                    result_text = await tool.execute(**tc.args)
                except Exception as e:
                    result_text = f"错误: {e}"
                if self.renderer:
                    self.renderer.render_tool_result(result_text, is_error=result_text.startswith("错误"))
                tool_results.append(ToolResult(tool_call_id=tc.id, content=result_text))

            self.messages.append(Message(
                role="tool_result",
                tool_results=tool_results,
            ))
            self._truncate_history()

    def _truncate_history(self) -> None:
        """仅保留最近的消息，确保不超出上下文窗口。"""
        if len(self.messages) > self.MAX_MESSAGES:
            self.messages = self.messages[-self.MAX_MESSAGES:]
```

- [ ] **步骤 2：编写截断测试**

创建 `tests/test_session_history.py`：

```python
from koda.llm.types import Message
from koda.agent.loop import AgentLoop


class CountingProvider:
    def __init__(self):
        self.message_counts = []

    async def chat(self, messages, tools):
        self.message_counts.append(len(messages))
        return Message(role="assistant", content="完成")


class NoopRegistry:
    def get_schemas(self):
        return []
    def route(self, name):
        raise KeyError(name)



async def test_截断保证消息数不超过上限():
    provider = CountingProvider()
    tools = NoopRegistry()
    loop = AgentLoop(provider=provider, tools=tools, renderer=None)

    for i in range(150):
        await loop.run(f"msg {i}")

    for count in provider.message_counts:
        assert count <= AgentLoop.MAX_MESSAGES
```

- [ ] **步骤 3：提交**

```bash
git add src/koda/agent/loop.py tests/test_session_history.py
git commit -m "feat: 添加上下文窗口截断（100 条消息上限）"
```

### 任务 6.2：权限确认系统

**文件：**
- 新建：`src/koda/tools/permissions.py`
- 修改：`src/koda/tools/execute.py`

- [ ] **步骤 1：编写 `src/koda/tools/permissions.py`**

```python
"""危险操作的权限系统。"""

DANGEROUS_PATTERNS = [
    "rm -rf",
    "git reset --hard",
    "git push --force",
    "DROP",
    "DELETE FROM",
    "shutdown",
    "reboot",
]


def is_dangerous(command: str) -> bool:
    """检查 shell 命令是否匹配已知危险模式。"""
    lower = command.lower()
    for pattern in DANGEROUS_PATTERNS:
        if pattern.lower() in lower:
            return True
    return False


def confirm_action(action_description: str) -> bool:
    """执行前询问用户确认。"""
    print(f"\n[警告] {action_description}")
    response = input("确认执行？(y/N): ").strip().lower()
    return response in ("y", "yes")
```

- [ ] **步骤 2：修改 ExecuteTool 加入权限检查**

```python
"""Shell 命令执行工具。"""
import asyncio
from koda.tools.base import Tool
from koda.tools.permissions import is_dangerous, confirm_action


class ExecuteTool(Tool):
    name = "execute"
    description = "执行 shell 命令并返回输出。"
    parameters = {
        "type": "object",
        "properties": {
            "cmd": {"type": "string", "description": "要执行的 shell 命令"}
        },
        "required": ["cmd"],
    }

    async def execute(self, cmd: str) -> str:
        if is_dangerous(cmd):
            if not confirm_action(f"检测到危险命令: {cmd}"):
                return "命令已被用户取消。"
        try:
            proc = await asyncio.create_subprocess_shell(
                cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, stderr = await proc.communicate()
            if proc.returncode != 0:
                return f"错误（退出码 {proc.returncode}）: {stderr.decode().strip()}"
            return stdout.decode().strip() or "OK"
        except Exception as e:
            return f"执行命令出错: {e}"
```

- [ ] **步骤 3：编写测试**

创建 `tests/test_permissions.py`：

```python
from koda.tools.permissions import is_dangerous


def test_detects_dangerous_commands():
    assert is_dangerous("rm -rf /tmp/*")
    assert is_dangerous("git push --force origin main")
    assert is_dangerous("DROP TABLE users")


def test_allows_safe_commands():
    assert not is_dangerous("ls -la")
    assert not is_dangerous("echo hello")
    assert not is_dangerous("git status")
```

- [ ] **步骤 4：运行测试确认通过**

执行：`pytest tests/test_permissions.py -v`
预期：2 PASS

- [ ] **步骤 5：提交**

```bash
git add src/koda/tools/permissions.py src/koda/tools/execute.py tests/test_permissions.py
git commit -m "feat: 添加危险命令检测和用户确认机制"
```

### 任务 6.3：错误处理与指数退避重试

**文件：**
- 修改：`src/koda/agent/loop.py`

- [ ] **步骤 1：给 AgentLoop 添加重试逻辑**

```python
"""Agent 循环，含重试和错误边界。"""
import asyncio
from koda.llm.types import Message, ToolResult


class AgentLoop:
    MAX_MESSAGES = 100
    MAX_RETRIES = 3
    BASE_DELAY = 1.0

    def __init__(self, provider, tools, renderer):
        self.provider = provider
        self.tools = tools
        self.renderer = renderer
        self.messages: list[Message] = []

    async def run(self, user_input: str) -> str:
        self.messages.append(Message(role="user", content=user_input))
        self._truncate_history()

        while True:
            schemas = self.tools.get_schemas() if self.tools else []

            response = await self._chat_with_retry(schemas)
            if response is None:
                return "错误：多次重试后仍无法从 LLM 获取响应。"

            self.messages.append(response)

            if not response.tool_calls:
                return response.content or "（无响应）"

            tool_results = []
            for tc in response.tool_calls:
                tool_results.append(await self._execute_tool(tc))

            self.messages.append(Message(role="tool_result", tool_results=tool_results))
            self._truncate_history()

    async def _chat_with_retry(self, schemas: list[dict]) -> Message | None:
        for attempt in range(self.MAX_RETRIES):
            try:
                return await self.provider.chat(self.messages, schemas)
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

    async def _execute_tool(self, tc) -> ToolResult:
        if self.renderer:
            self.renderer.render_tool_call(tc.name, tc.args)
        try:
            tool = self.tools.route(tc.name)
            result_text = await tool.execute(**tc.args)
            is_error = result_text.startswith("错误") or result_text.startswith("Error")
        except Exception as e:
            result_text = f"错误: {e}"
            is_error = True
        if self.renderer:
            self.renderer.render_tool_result(result_text, is_error=is_error)
        return ToolResult(tool_call_id=tc.id, content=result_text, is_error=is_error)

    def _truncate_history(self) -> None:
        if len(self.messages) > self.MAX_MESSAGES:
            self.messages = self.messages[-self.MAX_MESSAGES:]
```

- [ ] **步骤 2：编写重试测试**

```python
# 添加到 tests/test_agent_loop.py：


async def test_agent_loop_错误后重试最终成功():
    class FailingThenWorkingProvider:
        def __init__(self):
            self.attempts = 0

        async def chat(self, messages, tools):
            self.attempts += 1
            if self.attempts < 3:
                raise ConnectionError("临时故障")
            return Message(role="assistant", content="终于成功了")

    loop = AgentLoop(FailingThenWorkingProvider(), NoopTools(), None)
    result = await loop.run("test")
    assert result == "终于成功了"


class NoopTools:
    def get_schemas(self):
        return []
    def route(self, name):
        raise KeyError(name)
```

- [ ] **步骤 3：运行测试**

执行：`pytest tests/test_agent_loop.py -v`
预期：全部通过

- [ ] **步骤 4：提交**

```bash
git add src/koda/agent/loop.py tests/test_agent_loop.py
git commit -m "feat: 添加指数退避重试和错误边界处理"
```

### 任务 6.4：CLI 打磨——帮助和参数

**文件：**
- 修改：`src/koda/cli.py`

- [ ] **步骤 1：完善 CLI 完整帮助文本**

```python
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
        from koda.llm.openai import OpenAIProvider
        inner = OpenAIProvider(
            api_key=config["openai_api_key"] or "not-needed",
            base_url=config["openai_base_url"],
            model=config["model"] or "llama-3",
        )
        return ReActProvider(inner)
    else:
        return ClaudeProvider(
            api_key=config["anthropic_api_key"],
            base_url=config.get("anthropic_base_url", ""),
            model=config.get("model", "claude-3-5-sonnet-20241022"),
        )


def create_tools(provider, renderer) -> ToolRegistry:
    """构造工具注册表。SpawnAgentTool 自切片 5 起已注册，此处抽出为函数以便复用。"""
    tools = ToolRegistry()
    tools.register(ReadFileTool())
    tools.register(WriteFileTool())
    tools.register(ExecuteTool())
    tools.register(SearchTool())
    tools.register(SpawnAgentTool(provider=provider, tools=tools, renderer=renderer))
    return tools


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="koda",
        description="Koda2 — CLI AI Coding Agent。终端里的 AI 编程助手。",
        epilog="通过 .env 文件或环境变量设置 API Key。详见文档。",
    )
    parser.add_argument("--version", action="version", version=f"Koda2 v{VERSION}")
    parser.add_argument(
        "--provider", choices=["claude", "openai", "local"],
        default=None,
        help="LLM provider（默认：从 KODA_PROVIDER 环境变量读取，或 'claude'）",
    )
    parser.add_argument("--model", default=None, help="模型名称覆盖")
    parser.add_argument(
        "-p", "--prompt", default=None,
        help="单次提示词（非交互模式）",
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
    renderer = RichRenderer()
    tools = create_tools(provider, renderer)
    loop = AgentLoop(provider=provider, tools=tools, renderer=renderer)

    if args.prompt:
        response = asyncio.run(loop.run(args.prompt))
        renderer.print_markdown(response)
        return

    print(f"Koda2 v{VERSION} ({provider_name}) — 输入 'quit' 退出，/help 查看命令。")
    while True:
        try:
            user_input = input("\n> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if user_input.strip() == "quit":
            break
        if not user_input.strip():
            continue
        try:
            response = asyncio.run(loop.run(user_input))
            # 流式输出已实时打印 token，非流式路径由下方输出
            if response:
                print(f"\n{response}")
            else:
                print()
        except Exception as e:
            print(f"\n[错误] {e}", file=sys.stderr)


if __name__ == "__main__":
    main()
```

- [ ] **步骤 2：验证 CLI**

执行：`python -m koda --version`
预期：`Koda2 v0.1.0`

执行：`python -m koda --help`
预期：完整帮助文档，包含所有选项

执行：`python -m koda --provider claude -p "1+1 等于几？"`
预期：单次回复，无 REPL

- [ ] **步骤 3：提交**

```bash
git add src/koda/cli.py
git commit -m "feat: 完善 CLI，添加 --version、--prompt、错误处理、帮助文本"
```

### 任务 6.5：集成测试

**文件：**
- 新建：`tests/test_integration.py`

- [ ] **步骤 1：编写完整集成测试**

```python
"""端到端集成测试，使用脚本化 Fake Provider。"""
from koda.llm.types import Message, ToolCall
from koda.agent.loop import AgentLoop
from koda.tools.base import ToolRegistry
from koda.tools.read_file import ReadFileTool
from koda.tools.write_file import WriteFileTool


class ScriptedProvider:
    """按预设脚本依次返回响应的 Provider。"""
    def __init__(self, responses: list[Message]):
        self.responses = responses
        self.calls = 0

    async def chat(self, messages, tools):
        if self.calls >= len(self.responses):
            return Message(role="assistant", content="我完成了。")
        resp = self.responses[self.calls]
        self.calls += 1
        return resp



async def test_完整_agent_工作流_读文件_写文件(tmp_path):
    test_file = tmp_path / "target.py"
    test_file.write_text("旧内容")

    # 模拟：读文件 → 编辑 → 写文件
    script = [
        Message(
            role="assistant",
            tool_calls=[ToolCall(id="1", name="read_file", args={"path": str(test_file)})],
        ),
        Message(
            role="assistant",
            tool_calls=[ToolCall(id="2", name="write_file", args={
                "path": str(test_file),
                "content": "新内容",
            })],
        ),
        Message(role="assistant", content="文件更新成功！"),
    ]

    provider = ScriptedProvider(script)
    tools = ToolRegistry()
    tools.register(ReadFileTool())
    tools.register(WriteFileTool())

    loop = AgentLoop(provider=provider, tools=tools, renderer=None)
    result = await loop.run("更新 target.py")

    assert result == "文件更新成功！"
    assert test_file.read_text() == "新内容"
    assert provider.calls == 3



async def test_agent_优雅处理工具错误(tmp_path):
    script = [
        Message(
            role="assistant",
            tool_calls=[ToolCall(id="1", name="read_file", args={"path": str(tmp_path / "missing.txt")})],
        ),
        Message(role="assistant", content="文件未找到，我会处理的。"),
    ]

    provider = ScriptedProvider(script)
    tools = ToolRegistry()
    tools.register(ReadFileTool())

    loop = AgentLoop(provider=provider, tools=tools, renderer=None)
    result = await loop.run("读取 missing.txt")

    assert "文件未找到" in result
```

- [ ] **步骤 2：运行集成测试**

执行：`pytest tests/test_integration.py -v`
预期：2 PASS

- [ ] **步骤 3：提交**

```bash
git add tests/test_integration.py
git commit -m "test: 添加端到端集成测试，使用脚本化 Provider"
```

### 任务 6.6：最终验证

- [ ] **步骤 1：运行完整测试套件**

执行：`pytest tests/ -v`
预期：全部测试通过（共 65+ 个测试）

- [ ] **步骤 2：运行类型检查**

执行：`pip install mypy && mypy src/koda/ --ignore-missing-imports`
预期：无类型错误

- [ ] **步骤 3：手动冒烟测试**

执行：`python -m koda --version`
执行：`python -m koda --prompt "用 execute 工具列出当前目录的文件"`（需设置有效的 ANTHROPIC_API_KEY）
预期：Agent 使用 execute 工具运行 `ls` 并返回结果。

- [ ] **步骤 4：最终提交**

```bash
git add -A
git commit -m "chore: 完成 Koda2 v0.1.0——所有 6 个切片全部完成"
```

---

## 测试覆盖汇总

| 模块 | 测试文件 | 测试数 |
|------|----------|--------|
| config | `tests/test_config.py` | 2 |
| llm/base | `tests/test_llm_base.py` | 3 |
| llm/claude | `tests/test_llm_claude.py` | 2 |
| llm/openai | `tests/test_llm_openai.py` | 3 |
| llm/react | `tests/test_llm_react.py` | 3 |
| tools/base | `tests/test_tools_base.py` | 6 |
| tools/read_file | `tests/test_tools_read_file.py` | 3 |
| tools/write_file | `tests/test_tools_write_file.py` | 2 |
| tools/execute | `tests/test_tools_execute.py` | 3 |
| tools/search | `tests/test_tools_search.py` | 3 |
| agent/loop | `tests/test_agent_loop.py` | 4 |
| agent/sub_agent | `tests/test_sub_agent.py` | 3 |
| tools/spawn_agent | `tests/test_spawn_agent.py` | 4 |
| tui/renderer | `tests/test_tui_renderer.py` | 19 |
| streaming | `tests/test_streaming.py` | 4 |
| permissions | `tests/test_permissions.py` | 2 |
| session history | `tests/test_session_history.py` | 1 |
| integration | `tests/test_integration.py` | 2 |
| **合计** | | **69** |

---

## 依赖关系图

```
切片 1（骨架）────────────────────────────────────────────────────►
  任务 1.1（脚手架）
    └─► 任务 1.2（配置）
          └─► 任务 1.3（LLM 类型）
                └─► 任务 1.4（抽象 Provider）
                      └─► 任务 1.5（Claude 适配器）
                            └─► 任务 1.6（文本 REPL）

切片 2（工具循环）────────────────────────────────────────────────►
  任务 2.1（Tool 基类 + 注册中心）
    ├─► 任务 2.2（read_file）
    ├─► 任务 2.3（write_file）
    ├─► 任务 2.4（execute）
    ├─► 任务 2.5（search）
    └─► 任务 2.6（完整 Agent 循环）← 依赖以上全部

切片 3（Rich UI）─────────────────────────────────────────────────►
  任务 3.1（RichRenderer + spinner + _IncRenderer 增量渲染器）
    └─► 任务 3.2（流式 chat_stream + 接入 AgentLoop + CLI）

切片 4（多 Provider）─────────────────────────────────────────────►
  任务 4.1（OpenAI 适配器）
    └─► 任务 4.2（ReAct 适配器）
          └─► 任务 4.3（CLI 切换）

切片 5（子 Agent）────────────────────────────────────────────────►
  任务 5.1（sub_agent + spawn_agent 工具 + 工具子集隔离 + CLI 接入）
    └─► 任务 5.2（并行执行 + renderer 静默隔离）

切片 6（打磨）────────────────────────────────────────────────────►
  任务 6.1（会话历史）
  任务 6.2（权限系统）
  任务 6.3（错误处理 + 重试）
  任务 6.4（CLI 打磨）
  任务 6.5（集成测试）
  任务 6.6（最终验证）
```

同一行内的任务（如 2.2/2.3/2.4/2.5）可并行执行。每个任务内部严格按 TDD 顺序：测试 → 失败 → 实现 → 通过 → 提交。
