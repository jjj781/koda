# Slash command 与 command trigger 分叉——本地拦截优先，不统一接管所有 `/` 前缀

## 背景

Koda 里以 `/` 开头的用户输入其实来自两个不同子系统：

- **REPL 本地拦截**：`cli.py` 的交互循环里硬编码的 `/mode`、`/help`、`/mcp`，由 Koda 进程本地直接执行（切权限模式、打印帮助、调用 MCP prompt template），**不进 LLM**（`/mcp` 除外——它把渲染结果送进 `loop.run()`）。
- **Prompt 路由**：`PromptRouter` 通过 `MatchRule(type="command")` 匹配的 `/plan`、`/implement`，命中后**进 LLM** 并加载对应的 `TaskPrompt`（plan / implement）。这类 `/` 输入不被 REPL 拦截，原样作为 user_input 传给 `loop.run()`。

引入 Slash command 内置命令框架（`Command` 基类 + `CommandRegistry` + 派发器）后，派发器会成为第三套 `/` 前缀匹配机制。必须明确它和 prompt 路由的 `MatchRule(command)` 如何分工，否则两套机制在命令名空间上打架。

## 决策

Koda 里以 `/` 开头的输入刻意分作两类，归属不同子系统，**不统一接管**：

- **Slash command**：本地拦截执行的命令，注册进 `CommandRegistry`，由 REPL 派发器在交互循环里拦截执行。命中即终止，不进 LLM（除非命令自己返回 `INJECT` 把文本送进对话）。`/mode`、`/help`、`/mcp` 属此类。
- **command trigger**：prompt 路由系统里 `MatchRule(type="command")` 的触发词，匹配后进 `loop.run()`、由 `PromptRouter` 加载对应 `TaskPrompt`。`/plan`、`/implement` 属此类。它们**不注册进 `CommandRegistry`**。

派发规则——**本地优先、一次拦截**：REPL 收到 `/` 开头的输入后先查 `CommandRegistry`：命中则由框架执行、根据 `CommandResult` 决定 `handled`（继续 prompt）或 `inject`（送 LLM）；未命中则原样送 `loop.run()`，由 `PromptRouter` 的 `MatchRule(command)` 接管。两者用命令名空间天然分隔——只要 Slash command 框架不注册 `/plan`、`/implement`，就不冲突。

## 理由

- **职责不混**：Slash command 的语义是"本地执行一个动作"（切模式、列清单、调 MCP），command trigger 的语义是"选一个 task prompt 喂给 LLM"。强行统一会让命令框架同时承担"执行动作"和"选 task prompt"两种职责。
- **不破坏 prompt 系统封装**：统一接管的备选要求把 `PromptRouter` 的 `MatchRule(command)` 匹配逻辑搬进命令框架，或在框架里再调一次路由——前者破坏 prompt 系统封装，后者引入两段路由的重复与顺序耦合。分叉让 prompt 路由完全不动，框架只管自己那类。
- **名空间分隔零成本**：两类命令的命名天然不重（本地命令是控制类 `/mode`/`/help`/`/mcp`，trigger 是任务类 `/plan`/`/implement`），靠"框架不注册 trigger 名"这一条约定即可避免冲突，无需中央注册表去重。
- **与既有分叉风格一致**：Koda 已有多处"同名不同物、刻意分叉"的术语约定（Prompt vs MCP Prompt template、Compaction vs Context）。Slash command vs command trigger 延续这一风格，`/` 前缀同名但归属不同子系统。

## 考虑过但拒绝的方案

- **框架统一接管所有 `/` 前缀**：由 Slash command 框架决定一个 `/` 输入是本地执行还是转交 prompt 路由。单一入口更"整齐"，但代价是框架要内置 prompt 路由的分支逻辑、或反向调用 `PromptRouter`，把两个子系统耦合成一个。本地命令和 task prompt 的演进节奏不同（前者是控制面、后者是任务面），耦合后任一方改动都要牵动框架。拒绝。

## 后果

- `/plan`、`/implement` 不出现在 `CommandRegistry`、也不被 `/help` 列入命令清单——未来读者若期望"所有 `/` 命令都在框架里注册"，会困惑。这正是本 ADR 要记录的"为什么"：它们是 prompt 系统的触发词，不是本地命令。CONTEXT.md 的 Slash 命令节显式标注这一分叉。
- 新增 Slash command 时必须避开已占用的 command trigger 名（`/plan`、`/implement` 及未来 prompt 路由新增的），否则本地优先拦截会遮蔽 trigger、导致 task prompt 永远加载不到。这是分叉带来的唯一约束，靠命名约定维持。
