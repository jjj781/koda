# Koda2 — 命令行 AI Coding Agent 设计文档

## 概述

Koda2 是一个类似 Claude Code 的命令行 AI Coding Agent，使用 Python 开发。支持多 LLM provider、核心工具调用、富终端 UI 和多 Agent 编排。

## 核心决策

| 决策 | 选择 | 理由 |
|------|------|------|
| LLM 后端 | 多 provider 抽象层 (Claude/OpenAI/本地) | 灵活性，不绑定单一供应商 |
| Agent 架构 | Tool-Use Native | 利用 LLM 原生 tool calling，最可靠 |
| 工具集 | 核心四件套 (read/write/execute/search) | Coding Agent 最小可用集 |
| 终端 UI | Rich 库 | 彩色输出、Markdown 渲染、代码高亮 |
| 多 Agent | 子 Agent 作为 tool call | 简洁且强大 |
| 开发策略 | 纵向切片 | 每步都有可运行产物 |

## 架构

### 项目结构

```
koda2/
├── pyproject.toml
├── src/
│   └── koda/
│       ├── __init__.py
│       ├── __main__.py          # 入口: python -m koda
│       ├── cli.py               # CLI 参数解析 (argparse)
│       ├── config.py            # 配置加载 (.env, config file)
│       ├── agent/
│       │   ├── __init__.py
│       │   ├── loop.py          # Agent 循环核心
│       │   └── sub_agent.py     # 子 Agent 派生
│       ├── llm/
│       │   ├── __init__.py
│       │   ├── types.py         # 统一类型: Message, ToolCall, ToolResult
│       │   ├── base.py          # AbstractProvider 基类
│       │   ├── claude.py        # Anthropic adapter
│       │   ├── openai.py        # OpenAI adapter
│       │   └── react.py         # ReAct fallback (给本地模型)
│       ├── tools/
│       │   ├── __init__.py
│       │   ├── base.py          # Tool 基类 + Registry
│       │   ├── read_file.py
│       │   ├── write_file.py
│       │   ├── execute.py       # shell 命令执行
│       │   └── search.py        # grep + glob
│       └── tui/
│           ├── __init__.py
│           └── renderer.py      # Rich 渲染器
└── tests/
```

### 核心抽象

#### LLM 统一类型 (`llm/types.py`)

```python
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
    content: str | None
    tool_calls: list[ToolCall] | None = None
    tool_results: list[ToolResult] | None = None
```

#### Provider 基类 (`llm/base.py`)

```python
class AbstractProvider(ABC):
    @abstractmethod
    async def chat(self, messages: list[Message], tools: list[ToolSchema]) -> Message:
        """发送消息，返回 assistant 消息（可能包含 tool_calls）"""
```

#### Tool 基类 (`tools/base.py`)

```python
class Tool(ABC):
    name: str
    description: str
    parameters: dict  # JSON Schema

    @abstractmethod
    async def execute(self, **kwargs) -> str:
        """执行工具，返回结果字符串"""

class ToolRegistry:
    def register(self, tool: Tool): ...
    def get_schemas(self) -> list[ToolSchema]: ...  # 给 LLM 的 tool 定义
    def route(self, name: str) -> Tool: ...
```

#### Agent Loop (`agent/loop.py`)

```python
class AgentLoop:
    def __init__(self, provider, tools, renderer):
        ...

    async def run(self, user_input: str) -> str:
        messages = [Message(role="user", content=user_input)]
        while True:
            response = await self.provider.chat(messages, self.tools.get_schemas())
            if not response.tool_calls:
                return response.content  # 纯文本 → 结束
            for tc in response.tool_calls:
                result = await self.tools.route(tc.name).execute(**tc.args)
                messages.append(tool_result_message(tc, result))
```

### 数据流

```
用户输入 "修改 main.py 的 bug"
    ↓
Agent Loop: messages = [user_msg]
    ↓
Provider.chat(messages, tools) → assistant_msg(tool_calls=[read_file("main.py")])
    ↓
ToolRegistry.route("read_file").execute(path="main.py") → file content
    ↓
messages.append(tool_result) → Provider.chat() → assistant_msg(tool_calls=[execute("sed ...")])
    ↓
ToolRegistry.route("execute").execute(cmd="sed ...") → "OK"
    ↓
messages.append(tool_result) → Provider.chat() → assistant_msg(content="已修复...")
    ↓
Agent Loop 结束 → 返回结果 → TUI 渲染
```

## 纵向切片（开发阶段）

### Slice 1: "Hello Koda" — 最小骨架

**目标：** 能在终端里和 LLM 对话

- 项目骨架：`pyproject.toml`、目录结构、入口点
- 配置系统：读取 `.env` 中的 API key
- LLM 层：实现第一个 provider adapter（Claude API）
- 纯文本 REPL：`input()` 读取 → 调用 LLM → `print()` 输出
- **验证：** 运行 `python -m koda`，能和 Claude 进行多轮对话

### Slice 2: "Tool Loop" — Agent 核心循环

**目标：** LLM 能调用工具，形成完整的 agent loop

- Tool 抽象：`Tool` 基类 + 注册/路由机制
- 核心四工具实现：
  - `read_file` — 读文件
  - `write_file` — 写文件
  - `execute` — 执行 shell 命令
  - `search` — 合并 grep（内容搜索）和 glob（文件名匹配），通过 `mode` 参数区分：`search(pattern, path, mode="grep")` 或 `search(pattern, path, mode="glob")`
- Agent Loop：`user_input → LLM → tool_calls → execute → result → LLM → ...` 直到 LLM 返回纯文本（无 tool call）
- **验证：** 让 koda2 读取一个文件并修改它

### Slice 3: "Rich UI" — 终端美化

**目标：** 看起来像 Claude Code

- 用 Rich 库实现：彩色输出、Markdown 渲染、代码高亮
- Tool 调用可视化：显示工具名、参数、执行状态
- 流式输出：LLM token 实时显示
- 进度指示器：工具执行中的 spinner
- **验证：** 视觉体验接近 Claude Code

### Slice 4: "Multi-Provider" — 多 LLM 支持

**目标：** 支持切换不同 LLM

- Provider 抽象层：统一的 `Message`、`ToolCall`、`ToolResult` 类型
- OpenAI adapter
- ReAct fallback adapter（给不支持 tool calling 的模型）
- CLI 参数切换：`--provider claude/openai/local`
- **验证：** 同一个任务用不同 provider 都能完成

### Slice 5: "Sub-Agent" — 多 Agent 编排

**目标：** 主 Agent 能派生子 Agent 并行工作

- `spawn_agent` 工具：创建子 agent loop
- 子 Agent 继承工具系统，可配置可用工具子集
- 结果汇聚：子 Agent 结果回传主 Agent
- 并发执行：多个子 Agent 可同时运行
- **验证：** 主 Agent 分派两个子任务并行完成

### Slice 6: "Polish" — 打磨与完善

**目标：** 生产级品质

- 会话历史管理（上下文窗口截断策略）
- 错误处理与优雅降级
- 权限确认机制（危险操作前询问）
- `--help` / CLI 参数完善
- 单元测试 + 集成测试

## 依赖库

| 用途 | 库 | 说明 |
|------|-----|------|
| LLM 调用 | `anthropic` + `openai` | 各 provider 官方 SDK |
| 终端 UI | `rich` | Markdown 渲染、表格、进度条、语法高亮 |
| CLI 解析 | `argparse` | 标准库，够用 |
| 配置 | `python-dotenv` | .env 文件加载 |
| 异步 | `asyncio` | agent loop 和并发子 agent |
| 测试 | `pytest` + `pytest-asyncio` | 标准组合 |

**不引入的：** Textual（太重）、LangChain（抽象过度）、Pydantic（V1 不必要）

## 关键设计决策

1. **异步优先** — 所有 I/O 操作用 `async/await`，agent loop 涉及 LLM 网络调用 + shell 命令执行 + 并发子 Agent
2. **Tool 定义即 JSON Schema** — Tool 的 `parameters` 直接用 JSON Schema 格式，和 Claude/OpenAI 的 tool calling API 原生兼容
3. **子 Agent 共享进程** — 子 Agent 是同一 asyncio event loop 中的独立 AgentLoop 实例，共享 ToolRegistry，独立 message history
4. **流式输出** — LLM 响应通过 streaming 逐 token 显示，Tool call 参数流式收集
5. **错误边界** — Tool 执行失败 → 结果返回 LLM 自行调整；LLM API 错误 → 指数退避重试；子 Agent 崩溃 → 错误回传主 Agent
