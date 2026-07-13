# Koda2

> 一个运行在终端里的多模型 AI Coding Agent，用 Python 从零实现。
> 多 LLM Provider · 工具调用循环 · Rich 流式 UI · 四级权限 · MCP 集成 · 上下文压缩 · Skill / Agent 角色 · Git Worktree 编排。

Koda2 把"和 LLM 对话"升级成"让 LLM 在你的代码仓库里自主干活"：读文件、写文件、跑命令、搜代码、并行派子 Agent、按 Git worktree 隔离多分支推进——全程在可配置的权限边界与沙箱内进行，危险操作有黑名单兜底，长任务有自动压缩防上下文爆炸。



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



## 特性

- **自然语言驱动**：一句话描述任务，Agent 自主规划并执行到完成。
- **自主 Agent Loop**：模型自己判断要不要继续调工具，不需要就自动停——从聊天机器人变成真正的 Agent。
- **系统提示词组装管线**：让 Agent 知道自己是谁、该遵守什么规则、用什么语气交互，不只是能干活，而是能干得像样。
- **多厂商模型支持**：可接入多家 LLM 提供商的 API。
- **五层安全体系**：四级权限 + 三类黑名单 + 可变沙箱，在自主性与安全性之间取得平衡。
- **双层上下文压缩**：大结果落盘 + 自动摘要，让长会话不爆窗口、不丢上下文。
- **MCP 工具延迟加载**：借鉴 Claude 的懒加载思路，工具定义 Token 占用下降 85%+。
- **Slash 命令本地拦截**：系统控制指令毫秒级响应，100% 确定性，不消耗模型算力。
- **多 Agent 协作**：Git Worktree 文件级隔离 + 文件邮箱异步通信，leader 拆任务、子 Agent 并行干活。

---

## 架构

Koda 由几个核心子系统组成，各自解决 Agent 落地时的一个具体痛点：

| 子系统 | 解决的问题 |
| --- | --- |
| Agent Loop | 让模型自主连续调用工具，不需要人盯每一步 |
| 系统提示词组装管线 | 同样的模型和工具，不同 prompt 表现天差地别 |
| 安全系统 | 一个能自己跑 Bash 的 Agent 很危险（曾在沙箱里尝试 `rm -rf`） |
| 上下文压缩 | 编码任务的"上下文膨胀"速度极其惊人 |
| MCP 延迟加载 | 工具定义全量注入会撑爆上下文窗口并拖慢响应 |
| Slash 本地拦截 | 用概率模型处理确定性任务是杀鸡用牛刀，且延迟不可接受 |
| 多 Agent 协作 | 单 Agent 的上下文窗口与注意力瓶颈、串行效率低 |

---

## 核心工具

Agent 内置六个基础工具，覆盖终端编程的最小动作集：

- 读文件
- 写文件
- 改文件
- 执行命令
- 找文件
- 搜内容

有了工具之后 Agent 能做事，配合 Agent Loop 才从聊天机器人变成 Agent。

---

## 技术亮点

### MCP 工具延迟加载

**痛点**：接入 MCP 协议后可挂载大量外部工具。百级工具场景下，全量注入 JSON Schema 会吃掉 1–2 万 Token，直接压缩后面有效代码上下文的生命周期；输入越长首 Token 越慢（TTFT 拉高成本与延迟）；而单次任务里 80% 情况只用 20% 的核心工具，全量加载极不经济。

**方案**：借鉴 Claude 的懒加载思路——平时只在系统提示词里列工具名字，不传完整 schema。模型需要某工具时先调 `ToolSearchTool` 搜索，搜到后返回 `tool_reference` 内容块，API 服务端识别后在下一轮请求把完整 schema 展开注入。

**实测结果**：58 个 MCP 工具 + 6 个内置工具，模拟 10 轮对话、中途激活 2 个工具的 benchmark 中，全量加载每轮仅在工具定义上就吃掉 15,000+ Token；延迟加载只需 1,800–2,400 Token。全会话累计节省 **85.6%**，单轮最高省到 **88%**。

### Slash 命令本地拦截

**痛点**：哪怕只是切个模式也要经历一次完整网络往返等 TTFT，终端"快问快答"场景下卡顿感极强；让概率模型处理需要 100% 准确率的系统状态切换面临幻觉与解析错误风险；纯控制类交互进入上下文还浪费费用、干扰模型注意力。

**方案**：在输入进入 LLM 路由前实现轻量前置派发器（Dispatcher），采用"本地拦截优先"策略，对首 Token 精确匹配；命中 Slash 命令集合直接本地执行，根本不触发网络请求。

**结果**：系统控制指令从秒级降到毫秒级，保障 100% 稳定性，把昂贵的算力和上下文留给真正的代码读写与搜索。

### 上下文压缩（Compaction）

**痛点**：Coding Agent 执行任务产生海量中间数据——`grep` 搜索、几百行日志、长代码文件、复杂 Git Diff 瞬间吃掉几万 Token，128K/200K 窗口几个回合就被撑爆；长会话里还容易"中间迷失（Lost in the Middle）"，甚至写着新功能时把已修好的旧 Bug 带回来；成本与 TTFT 随上下文增长指数上升。

**方案调研**：

- *Claude Code*：渐进式治理，低成本手段优先。微压缩自动清理旧工具返回只留结论 → 会话记忆裁剪保留核心元数据 → token 冲到窗口阈值（如 200K 到 167K）才触发全量 AutoCompact，fork 独立压缩代理生成结构化摘要替换历史。
- *OpenAI Codex*：双路径并行。服务端原生压缩（黑盒、压缩比高、绑定 OpenAI 模型）+ 客户端交接式摘要（"像同事交接工作"，优先保护近期用户原始消息）。

**Koda 的实现**：双层压缩，哲学是能轻则轻。

- 第一层 **大结果存磁盘**：工具返回超阈值的部分写到磁盘只留摘要，几乎零成本零损失。
- 第二层 **全量摘要**：token 逼近窗口上限（如 167K）时调 LLM 生成结构化摘要替换历史消息。摘要提示词覆盖：主要请求与意图、关键技术概念、文件和代码段、问题解决过程、所有用户消息、待办任务、当前工作、可能的下一步。

**关键细节**：压缩的截断边界最让人头疼。Function Calling 协议有硬约束——每个 `tool_use` 必须有且只有一个 `tool_result` 配对。压缩若从中间切一刀，把 `tool_use` 留下却把 `tool_result` 压掉，下一轮 API 直接报协议错误。因此压缩逻辑必须只在完整对话轮次边界上切割，任何时候历史里的 `tool_use` 与 `tool_result` 都成对。

### 安全系统（四级权限 + 三类黑名单 + 可变沙箱）

工程落地最大挑战是"自主性与安全性的博弈"：模型一旦产生幻觉（误删代码、读敏感配置、跑危险脚本）后果灾难性；但事事弹窗询问又让 Agent 失去"自动驾驶"的意义。

**四级权限**（面向工作流的动态管控）：`Ask`（步步询问）、`Accept edits`（只确认代码修改）、`Plan`（计划模式）、`Bypass`（全自动）。核心是 `Plan` 模式（Human-in-the-loop）——跨文件重构或复杂脚本执行前，让模型先生成完整"执行计划图谱"，开发者做一次宏观 Review，批准后 Agent 再自动闭环执行。

**三类黑名单**（写死在 Dispatcher 里的绝对红线）：命令黑名单（拦截 `rm -rf`、重置网络等）、路径黑名单（禁止访问 `~/.ssh` 或脱离当前 Git 工作区的敏感目录）、工具名黑名单（禁用特定高危内部工具）。即便开了 `Bypass`，一触碰就在本地拦截层直接拒绝，根本不发给操作系统。

**可变沙箱**：多 Agent 并行或 `Plan` 批准后大规模自动执行时，直接在主工作区操作很危险。引入 Git worktree 机制——Agent 领到复杂任务时自动创建 worktree，在隔离目录里自主读写、跑测试，实现文件级隔离，多个 Agent 并行处理不同分支互不干扰。

### 多 Agent 协作

单 Agent 两个致命问题：**上下文窗口与注意力瓶颈**（多文件读写迅速撑爆窗口，同时维护多个文件逻辑状态时注意力发散，常出现"改了 B 却把 A 的关联逻辑改错"的幻觉）；**串行执行效率低**（耗时随影响面线性甚至指数增长）。

**方案**：用 Git Worktree 给每个子 Agent 独立工作目录避免文件冲突；用文件邮箱做异步通信；leader Agent 专门负责拆任务和调度，自己不碰代码。

