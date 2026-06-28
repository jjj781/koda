# Koda2

> 一个运行在终端里的多模型 AI Coding Agent，用 Python 从零实现。
> 多 LLM Provider · 工具调用循环 · Rich 流式 UI · 四级权限 · MCP 集成 · 上下文压缩 · Skill / Agent 角色 · Git Worktree 编排。

Koda2 把"和 LLM 对话"升级成"让 LLM 在你的代码仓库里自主干活"：读文件、写文件、跑命令、搜代码、并行派子 Agent、按 Git worktree 隔离多分支推进——全程在可配置的权限边界与沙箱内进行，危险操作有黑名单兜底，长任务有自动压缩防上下文爆炸。

---

## 目录

- [设计哲学](#设计哲学)
- [核心能力一览](#核心能力一览)
- [快速开始](#快速开始)
- [CLI 与环境变量](#cli-与环境变量)
- [架构总览](#架构总览)
- [子系统详解](#子系统详解)
  - [1. LLM Provider 抽象层](#1-llm-provider-抽象层)
  - [2. Agent Loop 与工具调用循环](#2-agent-loop-与工具调用循环)
  - [3. 工具系统](#3-工具系统)
  - [4. 多 Agent · Worktree 并行隔离](#4-多-agent--worktree-并行隔离)
  - [5. 权限系统（四级模式 + 黑名单 + 沙箱）](#5-权限系统四级模式--黑名单--沙箱)
  - [6. 上下文压缩 Compaction](#6-上下文压缩-compaction)
  - [7. Prompt 系统（三层提示词）](#7-prompt-系统三层提示词)
  - [8. Skill 技能包](#8-skill-技能包)
  - [9. Agent 角色系统](#9-agent-角色系统)
  - [10. MCP 集成（Model Context Protocol）](#10-mcp-集成model-context-protocol)
  - [11. Slash 命令与补全](#11-slash-命令与补全)
  - [12. 终端 UI](#12-终端-ui)
- [项目结构](#项目结构)
- [测试](#测试)
- [设计决策记录（ADR）](#设计决策记录adr)
- [开发历程](#开发历程)

---

## 设计哲学

Koda2 的几条贯穿性原则：

1. **外科手术式的最小抽象** — 不引入 LangChain/Pydantic/Textual，工具定义即 JSON Schema，provider 接口只有 `chat()`/`chat_stream()` 一条窄缝。
2. **同名不同物，刻意分叉** — Prompt / MCP / Skill / Agent 角色是四套各自独立的能力来源，接入路径互不吞并，宁可术语分叉也不互相混淆。
3. **底线优先** — 黑名单是绝对底线，哪怕 Bypass 模式也只是从"拦截"降级为"记录"。
4. **渐进披露** — Skill 清单始终在场、正文按需拉取；Compaction 不等撞墙才压，留余量主动压。
5. **本地优先、薄封装** — Worktree 直接复用 `git worktree`；token 计数用本地 tiktoken 离线估算；MCP 走官方 SDK 统一传输。

---

## 核心能力一览

| 能力 | 说明 |
|------|------|
| 多 Provider | Claude / OpenAI / 本地（OpenAI 兼容服务，无原生 tool calling 时走 ReAct 文本协议） |
| 工具循环 | LLM 原生 tool calling，`user → LLM → tool_calls → execute → result → LLM → ...` 直到纯文本返回 |
| 内置工具 | `read_file` `write_file` `execute` `search` `spawn_agent` `worktree` `read_skill` |
| 权限 | Ask / Accept edits / Plan / Bypass 四级模式，命令/路径/工具名三类黑名单，可变沙箱 |
| 上下文压缩 | 双水位线（低 60% 触发 / 高 40% 回落），按 Tool turn 分组压成滚动摘要，失败硬裁降级 |
| Prompt | SystemPrompt / TaskPrompt / ToolPrompt 三层，按关键词+命令路由，自动去重排序拼接 |
| Skill | `.koda/skills/<name>/SKILL.md` 清单始终在场，正文按需 `read_skill` 拉取 |
| Agent 角色 | `.koda/agents/<name>/AGENT.md`，`spawn_agent` 用 `@role:` 指派专家身份与工具子集 |
| MCP | 支持 stdio / http 传输，Tools / Resources / Prompts 三原语，懒连接 + 5 分钟空闲关闭 |
| Worktree | 复用 `git worktree`，add/list/goto/remove 四动作，活跃 worktree 作软基准 cwd |
| Slash 命令 | `prompt_toolkit` 补全菜单，`/mode` `/compact` `/clear` `/review` 及每个 skill/agent 名/MCP prompt |
| 流式 UI | Rich 增量 Markdown 渲染，逐 token 显示，工具调用/结果带状态色 |

---

## 快速开始

### 环境要求

- Python **3.12+**
- 一个 LLM API Key（Anthropic 或 OpenAI）
- （可选）本地 Git，用于沙箱探测与 Worktree 编排
- （可选）Node.js + npx，用于跑 stdio 类 MCP server

### 安装

```bash
git clone <repo-url> koda2 && cd koda2

# 创建虚拟环境（任选其一）
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate

# 可编辑安装（会拉起 anthropic/openai/rich/prompt_toolkit 等依赖）
pip install -e ".[dev]"
```

### 配置 API Key

复制环境变量模板并填入：

```bash
cp .env.example .env
```

```dotenv
# .env
ANTHROPIC_API_KEY=sk-ant-...
# OPENAI_API_KEY=sk-...
# OPENAI_BASE_URL=https://api.openai.com/v1

# Provider 选择：claude | openai | local
KODA_PROVIDER=claude

# 模型覆盖（留空用 provider 默认）
KODA_MODEL=
```

### 运行

```bash
# 交互式 REPL
koda
# 或：python -m koda

# 单次非交互提示（管道/脚本场景）
koda -p "给当前目录写一个 .gitignore" --permission-mode bypass
```

进入 REPL 后会看到：

```
Koda2 v0.1.0 (claude) — 输入 'quit' 退出，/help 查看命令。

> 帮我把 src 里的 TODO 列出来
```

> **非交互环境（stdin 非 TTY）** 不能使用 `ask`/`plan` 模式；用 `accept-edits` 时必须显式 `--permission-mode accept-edits` 指定，建议自动化场景用 `bypass`。

---

## CLI 与环境变量

### 命令行参数

| 参数 | 说明 |
|------|------|
| `--provider {claude,openai,local}` | 选择 LLM provider，覆盖 `KODA_PROVIDER` |
| `--model MODEL` | 模型名覆盖，覆盖 `KODA_MODEL` |
| `--permission-mode {ask,accept-edits,plan,bypass}` | 权限模式，默认 `accept-edits`，覆盖 `KODA_PERMISSION_MODE` |
| `-p, --prompt PROMPT` | 单次提示词（非交互模式） |
| `--version` | 显示版本 |

### 环境变量

| 变量 | 默认 | 说明 |
|------|------|------|
| `ANTHROPIC_API_KEY` | — | Claude API key |
| `ANTHROPIC_BASE_URL` | 空 | Claude 自定义端点（代理/自托管） |
| `OPENAI_API_KEY` | — | OpenAI API key |
| `OPENAI_BASE_URL` | `https://api.openai.com/v1` | OpenAI 端点（兼容服务指向本地） |
| `KODA_PROVIDER` | `claude` | `claude` / `openai` / `local` |
| `KODA_MODEL` | 空 | 模型名覆盖 |
| `KODA_PERMISSION_MODE` | 空 | 权限模式 |
| `KODA_SANDBOX_ROOT` | 空 | 显式沙箱根，覆盖 Git 根探测 |
| `KODA_POLICY_FILE` | `.koda/policy.yml` | 策略文件路径 |

> `local` provider 需把 `OPENAI_BASE_URL` 指向本地服务地址（如 Ollama / vLLM 的 OpenAI 兼容端点），否则报错。`local` 会用 `ReActProvider` 包装，给不支持原生 tool calling 的模型注入 `` 文本协议。

---

## 架构总览

```
┌─────────────────────────────────────────────────────────────┐
│  REPL (prompt_toolkit + SlashCompleter)  /  CLI -p 单次     │
└───────────────┬─────────────────────────────────────────────┘
                │ user_input
                ▼
┌─────────────────────────────────────────────────────────────┐
│  CommandRegistry.dispatch  →  Slash command 本地拦截         │
│  未命中 → 送 AgentLoop                                       │
└───────────────┬─────────────────────────────────────────────┘
                ▼
┌─────────────────────────────────────────────────────────────┐
│  AgentLoop.run                                               │
│   1. PromptComposer.compose → Message(role="system")        │
│   2. Compactor.maybe_compress（双水位线主动压）              │
│   3. while True:                                              │
│        provider.chat_stream(messages, tools) → assistant     │
│        无 tool_calls → return 纯文本                         │
│        有 tool_calls → PermissionEngine.authorize → execute  │
│                       → append tool_result → 再压缩/截断     │
└───┬───────────────┬───────────────────┬─────────────────────┘
    ▼               ▼                   ▼
┌────────┐   ┌──────────────┐    ┌────────────────────────┐
│Provider│   │ToolRegistry  │    │  PermissionEngine       │
│Claude/ │   │read/write/   │    │  (4 模式 + Blacklist +  │
│OpenAI/ │   │execute/.../  │    │   Sandbox + HITL)        │
│ReAct   │   │spawn_agent/  │    └────────────────────────┘
└────────┘   │worktree/...  │
   ▲         └──────┬───────┘
   │ 流式回调          │ 含 MCP 外部工具 (mcp__server__tool)
   └──────────────────┘
外部能力来源（四套分叉）:
  MCP server · Prompt 模板 · Skill 技能包 · Agent 角色
```

启动时 `cli.py:_async_main` 按固定顺序装配：配置加载 → API key 校验 → provider 创建 → Skill 扫描 → Agent 角色扫描 → WorktreeManager → MCP bootstrap（并行发现 Tools/Resources/Prompts）→ 工具注册 → 权限引擎 → `read_skill` 注册 → PromptComposer → Compactor → AgentLoop → CommandRegistry → PromptSession → REPL 循环。退出时 `mcp_registry.close_all()` 收尾。

---

## 子系统详解

### 1. LLM Provider 抽象层

`llm/base.py` 定义唯一接口：

```python
class AbstractProvider(ABC):
    context_window: int = 200_000          # 输入上下文窗口（不是输出上限）
    async def chat(self, messages, tools) -> Message: ...
    # 可选 async def chat_stream(messages, tools, on_text) -> Message
```

三个实现：

| Provider | 文件 | 关键点 |
|----------|------|--------|
| `ClaudeProvider` | `llm/claude.py` | `anthropic.AsyncAnthropic`；按模型名查表得 `context_window`；`chat_stream` 走 `messages.stream()`，`text_delta` 回调逐 token、`input_json_delta` 累积工具参数；`max_tokens=4096` 是**输出**上限 |
| `OpenAIProvider` | `llm/openai.py` | `openai.AsyncOpenAI`；按模型名查表；`stream=True` 时按 `index` 累积 tool_calls 的 id/name/arguments；tool_result 转 `role:"tool"` 消息 |
| `ReActProvider` | `llm/react.py` | 包装另一 provider，给无原生 tool calling 的模型注入 `REACT_SYSTEM_PROMPT`，教模型用 `` 文本协议；`_parse_tool_calls()` 正则提取 → json.loads |

统一类型 `llm/types.py`：`Message(role, content, tool_calls?, tool_results?)`、`ToolCall(id, name, args)`、`ToolResult(tool_call_id, content, is_error)`。

> **`context_window` 与 `max_tokens` 是两个不同的数字**：前者是模型单次接受的输入 Token 上限（Compaction 据此判断压缩时机），后者是输出上限。

### 2. Agent Loop 与工具调用循环

`agent/loop.py` 的 `AgentLoop` 是核心循环：

- `MAX_MESSAGES = 100`（硬截断兜底）、`MAX_RETRIES = 3`（指数退避 1s/2s）、`BASE_DELAY = 1.0`
- `run(user_input)`：
  1. `_compose_system_msg` 经 PromptComposer 生成一条 system 消息，`_ensure_system_message` 确保 messages[0] 是 system（已有则替换内容）
  2. `messages.append(user)` → `_maybe_compact` → `_truncate_history`
  3. 循环 `_chat_with_retry`：
     - 无 tool_calls → 若处于已批准的 Plan 尾声则 `_finish_plan()`，返回纯文本
     - 有 tool_calls → 逐个 `_execute_tool`，收集 tool_result 追加，再 compact/truncate
- `_execute_tool`：渲染工具调用 → `permission_engine.authorize(tc.name, tc.args)` → 不允许则返回错误 ToolResult → 允许则 `tools.route(name).execute(**args)`，异常捕获转成 `"错误: {e}"` 文本
- `_truncate_history`：超过 100 条时保留最近若干条，**且保证不拆散 tool_use/tool_result 配对**——截断点落在 tool_result 上时向前回补对应 assistant
- **Plan mode 特殊路径**：等待 Plan 时强制路由到 `/plan` 提示词；LLM 若调工具则注入"Plan mode 下请先输出 Plan"；解析出 `[tool] target — 说明` 格式步骤后请求 y/N 批准，拒绝则切回 Accept edits 并显式清状态（避免"拒绝批准后 PLAN 模式残留导致提示词锁死"）

流式优先：provider 有 `chat_stream` 且有 renderer 时用 `renderer.stream_live()` 上下文管理器逐 token 渲染。

### 3. 工具系统

`tools/base.py`：

```python
class Tool(ABC):
    name: str; description: str; parameters: dict   # JSON Schema
    async def execute(self, **kwargs) -> str        # 错误也返回字符串，不抛异常

class ToolRegistry:
    def register(tool); def route(name) -> Tool; def get_schemas() -> list[dict]
```

内置工具：

| 工具 | name | 参数 | 行为 |
|------|------|------|------|
| 读文件 | `read_file` | `path` | 1MB 上限；系统编码 → UTF-8 fallback；相对路径按 `cwd_provider` 拼接 |
| 写文件 | `write_file` | `path, content` | 自动 `mkdir parents`；返回 `"OK"` |
| 执行 | `execute` | `cmd` | `asyncio.create_subprocess_shell` + 60s 超时；系统编码解码 |
| 搜索 | `search` | `pattern, path, mode` | `mode="grep"` 内容正则搜；`mode="glob"` 文件名匹配 |
| 子 Agent | `spawn_agent` | `task?/tasks?, allowed_tools?, cwd?, cwds?` | 多任务 `asyncio.gather` 并行；`@role:` 前缀指派角色；子 Agent 不含 spawn_agent（防递归） |
| Worktree | `worktree` | `action, path?, branch?` | 委托 WorktreeManager 的 add/list/goto/remove |
| 读技能 | `read_skill` | `name` | 委托 SkillRegistry 拉取 SKILL.md 正文 |

MCP 运行时还会动态注册：`mcp__{server}__{tool}`（外部工具）、`read_resource`（读 MCP 资源）、`use_mcp_prompt`（调 MCP prompt）。

### 4. 多 Agent · Worktree 并行隔离

**子 Agent（`agent/sub_agent.py` + `tools/spawn_agent.py`）**：
- 子 Agent 是共享 event loop 的独立 `AgentLoop`，独立消息历史，结束即丢（**因此不注入 Compactor**）
- `_make_sub_tools` 防递归排除 spawn_agent；`ACCEPT_EDITS` 模式下默认禁 `execute`、仅保留只读工具
- `allowed_tools` 白名单可收窄；`readonly` 角色强制只读子集
- `spawn_agent` 支持 `@<role>:` 前缀 → 查 AgentRegistry → 把 `profile.system_prefix` 拼进子 Agent system 提示词、按 `profile.allowed_tools`/`profile.mode` 限定工具子集

**Worktree（`worktree/manager.py` + `tools/worktree.py`）**：
- 直接复用 `git worktree`，Koda 只做编排：`add`/`list`/`goto`/`remove`
- `active_path` 是**软状态**——只被工具派发层读作基准 cwd，绝不 `os.chdir`
- 相对路径以**启动 cwd**为基准（不以当前活跃 worktree），避免"goto 后基准被改"的顺序依赖陷阱
- `remove` 当前活跃 worktree 直接拒绝（"先 goto 别处"）
- `goto` 后 Sandbox 根变为**替换式** = `[当前活跃 worktree 根, 永远保留的原仓库根]`，离开即收回
- `cwd` 透传：带 `cwd` 的并行子 Agent 各自一套绑 cwd 的工具实例，不读会话级活跃状态 → 多 worktree 并行不互相 `goto` 覆盖

### 5. 权限系统（四级模式 + 黑名单 + 沙箱）

`permissions/engine.py` 的 `PermissionEngine.authorize(tool_name, args) -> (bool, reason)`：

**四级模式**：

| 模式 | 别名 | 行为 |
|------|------|------|
| Ask | `ask` | 任何改动环境的工具调用都需确认；只读在沙箱内放行 |
| Accept edits | `accept-edits` | 沙箱内文件读写自动放行；`execute`/删除/越界写仍确认（默认模式） |
| Plan | `plan` | 先生成 Plan → 批准 → 步骤内自动执行，计划外仍确认；`/mode plan` 同时加 plan 提示词 |
| Bypass | `bypass` | 全放行，危险操作仅记录不拦截；自动化场景用 |

**判定流程**（`check()`）：黑名单命中 → 读类 CONFIRM / 写类 DENY → 工具名黑名单 → 按模式分发 → 未知名工具默认 CONFIRM（填补 MCP 外部工具权限缺口）。`session_memory` 缓存已确认的 `(tool, target)` 避免重复确认。

**三类黑名单**（`policy.py`，内置不可移除，policy.yml 可追加）：
- 命令正则：`rm -rf`、`git reset --hard`、`git push --force`、`DROP`、`DELETE FROM`、`shutdown`、`reboot`
- 路径正则：`.env`、`.ssh/`、`.aws/`、`.gnupg/`、`id_rsa`、`.pem`、`/etc/`
- 工具名正则（MCP 集成时新增）：匹配 `mcp__server__tool` 全名或 `mcp__server__*` 通配

**沙箱**（`sandbox.py`）：`detect_sandbox_root` 优先 `KODA_SANDBOX_ROOT` → `git rev-parse --show-toplevel` → Git 根等于家目录则降级 cwd（避免把整个家目录当边界）。Worktree 引入后变为可变替换式根集。

**Worktree 权限谱**：`list` 纯读放行；`add`/`goto` accept-edits 下自动放行（越界创建为正常用例）；`remove` 破坏性动作走 HITL。

### 6. 上下文压缩 Compaction

`agent/compactor.py` 的 `Compactor` 让长任务不撞 `context_window`：

- **双水位线**：`low_watermark=0.6`（窗口 60% 触发压缩）、`high_watermark=0.4`（压到 40% 以下回落）、`max_summary_input_turns=20`（单次最多压 20 个 Tool turn）
- **预算口径**：system + 全部历史 messages + tools schema 三者 token 之和（与 API 计费口径一致），用本地 tiktoken (`cl100k_base`) 估算——多 provider 下无需每轮一次 `count_tokens` 网络往返，对 Claude 是 ~5-15% 近似
- **Tool turn 是压缩单元**：一条 assistant(tool_calls) + 紧随的 tool_result 不可分割，保证"调用→结果→决策"推理过程不被腰斩，也满足 Anthropic 配对约束
- **双水位主动压**：不等撞墙才压（否则摘要调用本身要把被压轮次塞进去、可能自撞窗口），在还有余量时主动压
- **滚动单条摘要**：`Message(role="user", content="[过往会话摘要]...")` 插在 system 之后；再次压缩把"旧摘要+新被压轮次"重新压成一条、覆盖原位（role=user 是为满足"首个非 system 消息必须是 user"）
- **摘要保留五要素**（`defaults/compaction.py` 约束）：用户原始意图与约束、已做关键决策及理由、已读改文件与要点、未完成事项/下一步、当前错误与假设——专为"长任务失忆后能接着干"
- **硬裁降级**（`_build_hard_summary`）：摘要那次 LLM 调用失败时，从最旧 Tool turn 直接丢弃（不调 LLM，从 tool calls 提取 name+args 截断 120 字符），丢记忆但不崩
- **仅主 Agent 注入**：子 Agent 历史结束即丢，给它压缩是白费一次摘要调用
- `/compact` 可手动强制压缩并打印释放统计

### 7. Prompt 系统（三层提示词）

`prompts/` 实现可维护、可测试、可迭代的提示词体系，最终只生成一条 `Message(role="system")` 注入对话最前。

```python
PromptTemplate(name, content, variables, tags).render({"tools": ...})   # {{variable}} 替换
SystemPrompt  priority=100   # 单槽位（多则取最高）
TaskPrompt    priority=50, match_rules   # 由 PromptRouter 选
ToolPrompt    priority=20, tool_names    # 与当前可用工具匹配，可多个
MatchRule(type="keyword", patterns=("写","实现",...))   # 包含即命中
MatchRule(type="command",  value="/plan")              # 开头即命中
```

**管线**：`PromptRouter.route(user_input)` 按命中规则数+priority 选 TaskPrompt（无命中 fallback `implement`）→ `PromptComposer.compose(SessionContext)` 取 system+task+匹配的 tool prompts → 按 tag 去重（同 tag 留最高 priority）→ priority 降序 → render `{{tools}}` → `\n\n---\n\n` 拼接。

**默认内容**（`prompts/defaults/`）：
- `system.py`：身份（谨慎务实工程师）、工作方式（理解→规划→小步执行→总结）、输出格式（`<thinking>`、3 段内）、安全约束、`{{tools}}` 变量
- `tasks.py`：`IMPLEMENT_PROMPT`（keyword 写/实现/create/add，command `/implement`，priority 50）；`PLAN_PROMPT`（keyword 计划/plan/方案，command `/plan`，priority 55）
- `tools.py`：`execute`/`write_file`/`read_file` 三个 ToolPrompt
- `compaction.py`：摘要五要素 + 旧摘要融合

`load_default_prompts` 还把 `skill_index_text`、`agent_index_text`、`system_prefix` 拼进 system content（清单始终在场、角色前缀在最前）。

### 8. Skill 技能包

Skill 是 LLM "按需拉取的专家方法论固化指令"，Koda 的**第三套能力来源**（与 MCP、Prompt 刻意分叉）。

- **形态**：`.koda/skills/<name>/SKILL.md` + `~/.koda/skills/<name>/SKILL.md`，项目级覆盖用户级同名
- **frontmatter**：仅取 `name`（kebab-case、必须等于目录名）与 `description`（一句话）；正文纯 markdown、**不做变量替换**、不代表可执行代码
- **渐进披露**：`SkillRegistry` 启动时扫一次建 `name→路径`映射；清单（name+description）始终注入 system prompt（低成本），正文由 LLM 判断相关时调 `read_skill(name)` 按需拉取
- **清单注入起点**：清单拼进 `DEFAULT_SYSTEM_PROMPT.content` 而非 PromptRegistry（system 是单槽位、且语义是"有哪些专家可请"的目录而非身份约束）
- **正文与 read 返回同等对待**：作为 tool_result 计入 Token budget、参与 Compaction、被压成摘要的一部分；**不给"用过哪个 skill"特权保留**——skill 可重新 `read_skill` 拉回、非易失（区别于"做了什么"的事实必须留摘要）
- 无 skill 时 `read_skill` 不注册、清单整段不注入（不宣称在场、避免 LLM 盲调）

### 9. Agent 角色系统

Agent 角色是**第四套能力来源**，与 Skill 形态最贴（约定式扫磁盘）但接入点完全不同：

- **形态**：`.koda/agents/<name>/AGENT.md` + `~/.koda/agents/<name>/AGENT.md`
- **frontmatter**：`name`（=目录名）、`description`、`allowed_tools`（可选白名单）、`mode`（可选 `"readonly"`/`"full"`，默认继承父 agent）、正文作 `system_prefix`
- **指派**：`spawn_agent` 的 `task` 首个 token 形如 `@<role>:` 时解析出角色 → 子 Agent 拿 `profile.system_prefix` 作系统提示词**前缀**、按 `allowed_tools`/`mode` 限定工具子集；无前缀 → 与今天完全一致；未知角色 → 不阻断、记警告按默认跑
- **不进 PromptRegistry / 不进 MatchRule 路由**（spawn 时显式 `@role` 派发，不按关键词猜）；**无独立只读拉取工具**（与 `read_skill` 分叉）——角色只在 spawn 时派发，不进对话历史作可重拉方法论
- **Leader-Worker 多轮分工**：leader 自主拆任务、spawn 角色化子 Agent、结果回喂后可再 spawn 迭代到收敛（靠 system 提示词元指令驱动，不引入 plan_team 工具或人为审批闸门）

### 10. MCP 集成（Model Context Protocol）

`mcp/` 让 Koda 作为 MCP **client** 接入外部 server 暴露的 Tools / Resources / Prompts 三原语。

- **配置**：`.koda/mcp.json` + `~/.koda/mcp.json`，项目级整体覆盖同名 server。**有意用 JSON 而非 YAML**——与 Claude Code / Cursor 生态配置兼容（与此同目录的 `.koda/policy.yml` 形成 YAML/JSON 格式分叉，换生态兼容性）
- **传输**：`stdio`（本地子进程，JSON-RPC over stdin/stdout）与 `http`（含 SSE / streamable-http），统一经官方 `mcp` SDK
- **分层连接**：发现层启动后并行 `tools/list`/`resources/list`/`prompts/list` 仅取清单喂 LLM；执行层懒连接——首次真正调用某 server 工具时才建完整会话，**空闲 5 分钟自动关闭**（释放子进程），同 server 并发复用同一条正在握手的连接
- **命名**：外部工具注册成 `mcp__{server}__{tool}` 双下划线三段式（与 Claude Code 一致），让 LLM 看出来源、让 ToolRegistry 反查目标 server、消除撞名；超 64 字符用 sha1 压缩 + 碰撞追加序号
- **内置配套工具**：`read_resource`（按 URI 读）、`use_mcp_prompt`（调 MCP prompt template）
- **外部工具权限缺口**：旧 PermissionEngine 只认内置工具名、未知名默认 ALLOW 的缺陷，集成时让 MCP 外部工具默认走 CONFIRM；新增工具名黑名单类（`mcp__server__*`）作底线
- **Plan mode 下的外部工具**：Plan step 的 `target_pattern` 匹配该工具调用参数的 JSON 序列化文本（通用、不为每工具定制）

项目自带 `.koda/mcp.json` 已接入了 `context7` server（stdio + readonly + auto_approve）。

### 11. Slash 命令与补全

`commands/`：以 `/` 开头、由 Koda 进程**本地拦截**的命令（不进 LLM）。

- `Command` 基类 + `CommandResult(action="handled"|"inject", text)`：handled = 命令自行打印、REPL 继续；inject = text 送 `loop.run()` 进 LLM
- REPL 派发器对 `/` 开头输入按首 token 精确匹配查 `CommandRegistry`；命中即执行；**未命中**原样送 LLM → 由 PromptRouter 的 command trigger（`/plan`、`/implement`）接管。两者同名但不同物：Slash command 走本地执行，command trigger 走 prompt 路由；派发器本地优先，新增 Slash 命令必须避开已占用 trigger 名

**内置命令**（`commands/builtin.py`）：

| 命令 | 行为 |
|------|------|
| `/ask` `/accept-edits` `/plan` `/bypass` | 切换权限模式（每个模式一个实例） |
| `/help` | 列出所有可用命令 + description |
| `/compact` | 强制压缩对话历史，打印 token 释放统计 |
| `/clear` | 清空对话历史（下次 run 自动重建 system） |
| `/review` | 取 `git diff HEAD` 拼审查指令注入 LLM |
| `/<skill-name>` | 动态：注入该 SKILL.md 全文 |
| `/<server>.<prompt>` | 动态：调 MCP prompt 注入 |

注册优先级：ModeSwitch → MCP prompts（名含 `.`）→ Skill（与保留名冲突跳过+警告，`RESERVED = {ask, plan, accept-edits, bypass, help, compact, clear, review}`）→ Help / Compact / Clear / Review。

`SlashCompleter`（`tui/completer.py`）用 `prompt_toolkit` 在输入 `/` 命令名段时弹出候选菜单，附 description 副文本；进入参数段后不再补全。

### 12. 终端 UI

`tui/renderer.py` 的 `RichRenderer` 基于 Rich：Markdown 渲染、工具调用/结果状态色、流式 spinner。

`_IncRenderer` 是**增量 Markdown 流式渲染器**，逐 token 解析状态机（TEXT / CODE_BLOCK / TABLE）：
- TEXT 态识别 ```` ```lang ```` 切代码块、行首 `|` 切表格、`#` 标题 ANSI 粗体、`**bold**`/`*italic*`/`` `code` `` 行内格式
- 未闭合标记（跨 token 的 `**bold**`、代码块、表格）保留缓冲区等余量补全，再 Rich Syntax/Table 渲染
- `finish()` 处理残留：未闭合代码块/表格按原文输出、末尾未闭合标题按粗体

---

## 项目结构

```
koda2/
├── pyproject.toml
├── .env.example
├── CONTEXT.md                  # 完整术语与概念字典
├── docs/
│   ├── adr/                     # 6 篇架构决策记录
│   ├── prompts/                 # eval checklist
│   ├── blog/                    # 切片 4/5 技术文章
│   └── superpowers/             # design spec + implementation plan
├── .koda/                       # 项目级配置/能力（约定式）
│   ├── mcp.json
│   └── skills/<name>/SKILL.md
├── .env
├── src/koda/
│   ├── __main__.py
│   ├── cli.py
│   ├── config.py
│   ├── agent/        loop · sub_agent · compactor · token_counter
│   ├── agents/       registry（Agent 角色）
│   ├── commands/     base · builtin · registry
│   ├── llm/          base · claude · openai · react · types
│   ├── mcp/          config · session · registry · tools
│   ├── permissions/  engine · policy · sandbox
│   ├── prompts/      base · registry · router · composer · loader · defaults/
│   ├── skills/       registry
│   ├── tools/        base · read_file · write_file · execute · search · spawn_agent · worktree · read_skill
│   ├── tui/          renderer · completer
│   └── worktree/     manager
└── tests/            ~30 个测试文件 + agent/ agents/ prompts/ skills/ test_mcp/ worktree/ 子目录
```

---

## 测试

约 3000 行测试，`pytest + pytest-asyncio`（`asyncio_mode = "auto"`），覆盖：

| 领域 | 主要测试 |
|------|----------|
| Agent 循环 | `test_agent_loop` `test_streaming` `test_session_history` |
| Compaction | `tests/agent/test_compactor_{trigger,grouping,summary,fallback}` `test_token_counter` |
| 子 Agent / 角色 | `test_sub_agent` `test_spawn_agent` `tests/agents/test_registry` |
| 工具 | `test_tools_*`（base/read_file/write_file/execute/search/read_skill） |
| 权限 | `test_permissions_engine` `test_permission_integration` `test_policy` `test_sandbox` `tests/worktree/test_permissions` |
| MCP | `tests/test_mcp/test_config` `test_tools_registry` |
| Worktree | `tests/worktree/test_{manager,tool,permissions,spawn_cwd}` |
| Prompt | `tests/prompts/test_{template,registry,router,composer,loader}` |
| Skill | `tests/skills/test_registry` |
| LLM Provider | `test_llm_{base,claude,openai,react}` |
| TUI / 命令 | `test_tui_renderer` `test_commands` |
| 集成 | `test_integration` `test_cli` `test_config` |

另外 `eval/` 含基于 `ScriptedProvider` 的 prompt eval 与人工 checklist。

```bash
pip install -e ".[dev]"
pytest                                    # 全量
pytest tests/worktree/                    # 按目录
pytest tests/agent/test_compactor_fallback.py
```

需要真实 API 的 Claude/OpenAI 测试默认 skip（无 key 不跑）。

---

## 设计决策记录（ADR）

`docs/adr/` 收录关键难逆转决策：

1. **ADR 0001** — 用 tiktoken 本地估算 Token，而非 provider 原生 `count_tokens`（多 provider 无对等接口、且每轮多一次往返）
2. **ADR 0002** — 压缩摘要用主对话的同一 provider 生成，而非独立压缩 provider
3. **ADR 0003** — Slash command 与 command trigger 分叉，本地拦截优先、不统一接管所有 `/` 前缀
4. **ADR 0004** — Skill 作为第三套能力来源，与 MCP、Prompt 刻意分叉不互相吞并
5. **ADR 0005** — `goto` 让 Sandbox 根从静态边界变为会话内可变（替换式）边界
6. **ADR 0006** — Worktree 并行隔离：`spawn_agent` 加可选 `cwd` 透传

---

## 开发历程

Koda2 按纵向切片（每步都有可运行产物）开发，每个切片对应一份 plan 与坊间文章：

1. **Hello Koda** — 最小骨架 + Claude adapter + 文本 REPL
2. **Tool Loop** — `Tool` 抽象 + 核心四工具 + Agent 循环
3. **Rich UI** — Markdown 渲染 + 工具可视化 + 流式输出
4. **Multi-Provider** — 统一类型 + OpenAI adapter + ReAct fallback + `--provider` 切换
5. **Sub-Agent** — `spawn_agent` 工具 + 并发子 Agent + 结果汇聚
6. **Polish** — 上下文截断 + 错误降级 + 权限确认 + 测试

之后引入子系统（均有 ADR + CONTEXT 术语记录）：Prompt 三层体系、MCP 集成、上下文压缩、Skill、Worktree 编排、Slash 命令补全、Agent Team 角色化派发。详见 `docs/superpowers/specs/`、`docs/blog/` 与 `CONTEXT.md`。

---

## 许可

本项目为个人开发，未声明开源许可。