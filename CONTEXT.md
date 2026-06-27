# Koda 权限与信任边界

Koda 是一个命令行 AI Coding Agent。本上下文定义它在执行工具调用时如何根据用户信任等级决定是否需要人工确认、哪些操作必须被拦截，以及文件操作的安全边界在哪里。

随着 MCP（Model Context Protocol）集成，本上下文也覆盖 Koda 如何把外部 MCP server 暴露的能力接入自身的工具/资源/提示词体系，以及这些外部能力如何穿过既有的权限边界。

随着上下文压缩（Compaction）能力引入，本上下文还覆盖 Koda 如何在有限 Token 预算内长时间运行——何时压缩对话历史、压缩成什么形态、以及压缩失败时如何降级。注意这里的 "Context" 指**对话历史所占的模型上下文窗口**，与 MCP 的 "Model Context Protocol"（协议名）、提示词层的 `SessionContext`（拼提示词时的会话上下文）是三个不同的东西，三者同名但不同物。

随着 Slash 命令框架引入，本上下文还覆盖 Koda 如何把交互式 REPL 里以 `/` 开头的用户输入分作两类——由进程本地拦截执行的 **Slash command** 与由 prompt 路由匹配的 **command trigger**——以及二者如何靠命令名空间分隔、避免互相遮蔽。

随着 Skill 技能包系统引入，本上下文还覆盖 Koda 如何让 LLM 在不预先塞满 system prompt 的前提下，按需获取"专家怎么做某类工作"的固化指令——skill 清单始终在场、正文按需拉取。Skill 与 MCP server（外部能力来源）、Prompt（内部提示词模板）三者各自独立、刻意分叉，是 Koda 的第三套能力来源。

随着 Worktree 编排能力引入，本上下文还覆盖 Koda 如何让 Agent 与用户在不分裂主工作目录的前提下，按 Git worktree 隔离出多条独立分支+工作目录并行推进——创建、列举、切换"站在哪里"、删除。它直接复用 Git 原生 `git worktree`，不在 Koda 内部模拟版本控制；切换通过维护一个会话状态的"活跃 worktree"作为基准 cwd，而不 `os.chdir` 改进程目录。

## Language

**Permission mode（权限模式）**：
用户选择的信任等级，决定工具调用在何时需要人工确认。分为四级：Ask permissions、Accept edits、Plan mode、Bypass permissions。默认模式为 Accept edits。可通过 CLI 参数、环境变量 `KODA_PERMISSION_MODE`、运行时 `/mode` 命令或项目级策略文件切换。非交互环境（stdin 非 TTY）必须显式指定模式；Ask permissions 与 Plan mode 在非交互环境下不可用。

**Ask permissions**：
最保守模式。任何可能改变环境的工具调用（写文件、执行命令、生成子 Agent 等）在执行前都必须经过用户确认。
_Alias_: ask

**Accept edits**：
中等信任模式。文件读写在默认边界内自动执行，但执行 shell 命令、删除文件、写入边界外路径等潜在破坏性操作仍需确认。
_Alias_: accept-edits

**Plan mode**：
计划驱动模式。收到任务后 Agent 先生成一个一次性 Plan；用户批准后，Plan 中的步骤自动执行，随后系统自动切换到 Accept edits 模式并回退到默认任务提示词。Plan 执行期间若出现计划外的工具调用，仍需确认。`/mode plan` 同时切换 Permission mode 为 Plan mode 并加载 `plan` task prompt。
_Alias_: plan

**Plan**：
用户明确批准的一组工具调用步骤。每个步骤包含要使用的工具、允许作用的目标范围（模式），以及人类可读的意图说明。Plan 为一次性，执行完毕后失效；如需额外步骤，必须重新生成并批准新 Plan。

**Plan step**：
Plan 中的单个条目，格式为 `(tool, target_pattern)`。`tool` 是工具名称；`target_pattern` 对文件工具表示路径 glob（如 `src/**/*.py`），对 `execute` 表示命令前缀/正则（如 `pytest*`）。只读工具（`read_file`、`search`）在 Plan mode 下默认自动放行，但读取黑名单路径（如敏感配置、密钥文件）仍需确认。

**Bypass permissions**：
完全放行模式。不弹出任何确认，危险操作仅记录日志而不拦截。适用于完全受信任或自动化场景。
_Alias_: bypass

**Blacklist（黑名单）**：
一组永远不允许自动执行的正则模式或命令集合，包含危险命令模式（如 `rm -rf`、`git push --force`、`DROP TABLE`）和敏感路径模式（如 `~/.ssh/*`、`.env`、`/etc/*`）。内置黑名单不可移除，但用户可通过项目级策略文件追加自定义正则模式。命中黑名单的操作会被直接拒绝执行；扫描类工具（如 `search`）遇到黑名单路径时跳过并记录；在 Bypass permissions 下仅记录警告而不拦截。

**Policy file（策略文件）**：
位于项目根目录 `.koda/policy.yml` 的可选配置文件，用于声明默认 Permission mode、Sandbox 根目录，以及追加自定义 Blacklist 模式。自定义 Blacklist 追加到内置黑名单之后，不能移除内置项；文件不存在时使用系统默认值。

**Sandbox（沙箱）**：
文件操作的安全边界，默认等于当前项目的 Git 根目录；非 Git 项目回退到 Koda 启动时的工作目录。可通过环境变量 `KODA_SANDBOX_ROOT` 显式覆盖。如果 Git 根目录等于用户主目录，则降级为启动目录并提示用户，避免把整个家目录误当作安全边界。边界内的文件写操作在较宽松模式下自动放行；越界操作需要额外确认或被阻止。

**Sub-agent permissions**：
子 Agent 继承父 Agent 的 Permission mode、Sandbox 和 Blacklist，其 HITL 确认通过父 Agent 的交互通道完成。在 Accept edits 模式下，子 Agent 默认禁用 `execute`，仅允许 `read_file`、`write_file`、`search`；父 Agent 可通过 `allowed_tools` 显式开放更多权限。

**Human-in-the-loop（HITL，人在回路）**：
在 Agent 执行潜在影响环境的动作之前，必须由人类明确批准或拒绝的机制。确认提示应结构化展示工具、参数、影响和风险原因；默认选项为拒绝。最小实现支持每次单独确认，并可在同一会话内记忆用户对相同 `(tool, target_pattern)` 的决定。

**Audit log（审计日志）**：
记录权限相关事件的日志，默认开启。内容包括黑名单拦截、HITL 确认/拒绝、Permission mode 切换、Plan 批准/偏离，以及 Bypass permissions 下执行的危险操作。日志按日期轮转，用于事后排查。

## MCP 集成

**MCP server（MCP 服务器）**：
一个遵循 Model Context Protocol 的外部进程或远程服务，向 Koda 暴露 Tools、Resources、Prompts 三种原语中的一种或多种。Koda 作为 MCP **client** 连接 server，把 server 暴露的能力接入自身的工具/资源/提示词体系。Server 不是 Koda 的内置工具，而是运行期动态发现的能力来源。
_Avoid_: 插件、扩展、tool server

**MCP primitive（MCP 原语）**：
MCP server 能暴露的三种能力类型：**Tools**（可执行的动作，与 Koda 内置工具同构）、**Resources**（可读取的数据，按 URI 寻址）、**Prompts**（可注入的提示词模板）。Koda v1 三者都支持，但分三个独立切片实现，Tools 优先。
_Avoid_: 能力、feature

**MCP transport（MCP 传输）**：
Koda 与 MCP server 之间的通信方式。v1 支持两种：**stdio**（本地子进程，Koda 启动并管理其生命周期，JSON-RPC over stdin/stdout）和 **http**（远程服务，含 SSE / streamable-http 变体）。两者都通过官方 `mcp` Python SDK 统一为相同的 client session 接口，上层不感知传输差异。

**MCP client session（MCP 客户端会话）**：
Koda 内部代表"与某个 MCP server 的一条活跃连接"的对象，封装协议握手、工具/资源/提示词发现、调用派发。每个被连接的 server 对应一个 session。Session 的建立分两层：**发现层**在 Koda 启动后、首轮 LLM 调用前，对所有 enabled server 并行执行轻量 `tools/list`/`resources/list`/`prompts/list`，仅取能力清单喂给 LLM；**执行层**采用懒连接——首次真正调用某 server 的工具/资源时才建立完整会话，空闲 5 分钟后自动关闭以释放资源（尤其 stdio 子进程）。这种分层解决了"懒连接与每轮暴露完整 schema 之间的矛盾"：LLM 始终能看到全部 MCP 工具名，但完整会话按需建立。执行层要求 session 内含一个连接状态机与 per-server 锁——同一 server 的并发调用必须复用同一条正在握手的连接、排队等待，而非各起一个子进程。

**MCP config（MCP 配置）**：
声明 Koda 要连接哪些 MCP server 及其传输参数的清单，采用 JSON 格式（与 Claude Code / Cursor / Codex 生态兼容，便于复用现成 server 配置）。分两层：项目级 `.koda/mcp.json` 与用户级 `~/.koda/mcp.json`，同名 server 项目级覆盖用户级。**有意采用 JSON 而非 YAML**——与同目录的 `.koda/policy.yml`（YAML）形成格式分叉，目的是换生态兼容性。

**External tool（外部工具）**：
来自 MCP server 的工具，在运行期被包装成 Koda 的 `Tool` 接口注册进 `ToolRegistry`，对 Agent loop 透明。与 `read_file`/`write_file` 等 **built-in tool（内置工具）** 相对。两者的 `input_schema` 都是 JSON Schema，但外部工具的参数 schema 和返回的 content blocks（text/image/resource）需在适配层完成拍平，转成 Koda `Tool` 期望的 `dict` 入参与 `str` 返回。

**External tool permission gap（外部工具权限缺口）**：
Koda 既有的 `PermissionEngine` 对工具名是硬编码的——`_target()`/`_check_accept_edits()` 等只识别内置工具名，任何未知工具名会落到 `Decision.ALLOW`。这意味着 MCP 外部工具（可能是 `delete_database` 这类破坏性动作）在 accept-edits 下会被无确认放行。该缺口必须在 MCP 集成时填补，否则权限边界形同虚设。
_Flagged ambiguity_: 这不是"新功能"，而是集成暴露的既有缺陷。

**External tool naming（外部工具命名约定）**：
MCP 外部工具注册进 `ToolRegistry` 时采用 `mcp__{server}__{tool}` 三段式命名（双下划线分隔），与 Claude Code 的约定一致。该前缀让 LLM 能从工具名看出来源，让 `ToolRegistry.route()` 能从名字反查出目标 server 并派发到对应的 MCP client session，并从根本上消除跨 server / 与内置工具的撞名。内置工具名（如 `read_file`）保持原样、不加前缀。

**Tool-name blacklist（工具名黑名单）**：
既有黑名单的两类——命令正则（管 `execute`）和路径正则（管 `read_file`/`write_file`/`search`）——都管不到 MCP 外部工具，因为后者既不是 shell 命令也不是文件路径（如 `mcp__db__drop_table`）。MCP 集成为黑名单新增第三类：按 `mcp__server__tool` 全名或 `mcp__server__*` 通配匹配的工具名黑名单，与命令/路径黑名单并列、同为底线。命中即拒（bypass 下仅记录）。这把"黑名单是底线"的承诺从内置工具延伸到外部工具。
_Flagged ambiguity_: 这不是新机制，而是既有底线对 MCP 工具的必要延伸。

**Plan mode vs external tool（Plan 模式与外部工具）**：
既有 Plan step 的 `target_pattern` 对文件工具是路径 glob、对 `execute` 是命令正则——两者都基于"内置工具的 target 语义已知"。MCP 外部工具的"目标"语义未知且因工具而异。MCP 集成规定：Plan step 出现 MCP 工具时，`target_pattern` 匹配该工具调用**参数的 JSON 序列化文本**（通用、不为每个工具定制）。只读 MCP 工具在 Plan mode 下与内置只读工具同等待遇（sandbox/黑名单通过即放行）。

**Prompt（Koda 提示词）**：
Koda 内部提示词体系里的模板，分 `SystemPrompt`/`TaskPrompt`/`ToolPrompt` 三层，由 `PromptRouter` 路由、`PromptComposer` 拼接，最终生成一条 `Message(role="system")` 注入到对话最前面。当本上下文单说"prompt"时，默认指这一类。
_Avoid_: 把它和 MCP 的 Prompt template 混为一谈。

**Prompt template（MCP 提示词模板）**：
MCP server 暴露的、带参数的提示词模板，client 用 `prompts/get` 取回渲染后的**消息列表**（可能是多轮对话片段）。它本质是"server 提供的、可参数化的对话片段"，与 Koda 的 **Prompt**（单块文本、走 PromptRegistry/PromptComposer）语义不同。**两者同名但不同物**，接入路径也独立——Prompt template 不注册进 `PromptRegistry`、不走 `PromptComposer`，而是通过单独的机制暴露给用户/LLM。这一术语分叉是有意为之，防止"把 MCP prompt 接进 prompts 系统"被误读为塞进 PromptRegistry。
_Flagged ambiguity_: "prompt" 一词在 Koda 与 MCP 两个语境下指代不同的东西，必须根据上下文区分。

## Slash 命令

**Slash command（斜杠命令）**：
用户在交互式 REPL 里输入、以 `/` 开头、由 Koda 进程**本地拦截并直接执行**的命令，不进 LLM（除非命令自身把产物注入对话）。由 `Command` 基类 + `CommandRegistry` 注册表 + REPL 派发器组成框架；`/mode`、`/help`、`/mcp` 是其内置命令。派发器在 REPL 循环里对 `/` 开头的输入按"首 token 精确匹配"查表，命中即执行、根据 `CommandResult` 决定后续动作。当本上下文单说"slash command"或"命令"时，默认指这一类。
_Avoid_: 把它和 prompt 路由的 command trigger 混为一谈。

**Command（命令基类）**：
Slash command 框架里所有内置命令的抽象基类（`src/koda/commands/base.py`），对齐 `Tool`/`PromptTemplate` 的"基类 + 注册表"范式。命令所需的外部依赖（`PermissionEngine`、`MCPRegistry`、`AgentLoop`、renderer 等）在构造期注入，`execute(args_str)` 只接收解析后的参数字符串。与 MCP 的 `Tool`（外部工具）无关——Command 是本地控制命令，不是 LLM 可调用的工具。

**CommandRegistry（命令注册表）**：
注册并派发 Slash command 的组件（`src/koda/commands/registry.py`），对齐 `ToolRegistry`/`PromptRegistry`。提供 `register`/`route`/`list_commands`/`dispatch`：`dispatch(input)` 对 `/` 开头的输入做首 token 精确匹配，命中返回 `CommandResult`、未命中返回 `None`（让 REPL 据此把输入原样送 `loop.run()`）。派发逻辑做成 registry 的方法，不另造独立的 Dispatcher 类。

**CommandResult（命令执行结果）**：
命令 `execute` 的返回值，二态 dataclass：`action="handled"`（命令已自行处理完毕、已打印，REPL 继续 prompt 下一轮，不进 LLM）或 `action="inject"`（命令返回一段 `text`，REPL 把它当 user_input 传给 `loop.run()`、进 LLM 对话）。命令的终端输出由命令自己通过注入的 renderer 打印，`CommandResult` 只表达"后续动作"不表达"打印什么"；命令出错（非法参数、调用失败）归入 `handled`——错误已自行打印、不进 LLM，不设专门的 error 态。

**command trigger（命令触发词）**：
prompt 路由系统里 `MatchRule(type="command")` 的触发词，以 `/` 开头，匹配后**进 `loop.run()`**、由 `PromptRouter` 加载对应的 `TaskPrompt`。`/plan`、`/implement` 属此类。它们**不注册进 `CommandRegistry`、不被 Slash command 框架拦截**——REPL 派发器未命中后，输入原样送 LLM，由 PromptRouter 的 MatchRule 接管。与 **Slash command** 同样以 `/` 开头，但归属不同子系统（prompt 注入 vs 本地执行），二者同名不同物。
_Flagged ambiguity_: "以 `/` 开头的输入"在 Koda 里分属 Slash command（本地拦截）与 command trigger（prompt 路由）两套机制，最易混淆。判定依据：在 `CommandRegistry` 里注册的是 Slash command，在 `MatchRule(command)` 里声明的是 command trigger；派发器本地优先，命中 Slash command 即终止，未命中才轮到 command trigger。详见 ADR 0003。

## 上下文压缩（Compaction）

**Context window（上下文窗口）**：
单个 LLM 模型一次调用能接收的输入 Token 上限，由模型本身决定（如 Claude 200k）。Koda 通过 provider 自报该值（`provider.context_window`），不写死。它与 adapter 里 `max_tokens=4096` 是两个不同的数字——后者是**输出**上限，前者是**输入**预算。AgentLoop 据此决定何时压缩。
_Avoid_: 把它和 `max_tokens`（输出上限）混为一谈。

**Token budget（Token 预算）**：
Compactor 用来判断"是否该压缩"的 Token 阈值，派生自 Context window。设高低两个水位：低水位（如窗口 60%）触发压缩，高水位（如 40%）是压缩后的回落目标。预算 = system 消息 + 全部历史 messages + tools schema 三者 Token 之和，与 API 实际计费口径一致；只数 messages 会漏算 system 和工具定义、使水位偏低。

**Token counter（Token 计数器）**：
用 tiktoken 在本地估算 Token 数的组件，对 Claude 模型为近似计数（Claude tokenizer 不公开，通常偏差 5–15%）。之所以不用 provider 原生 `count_tokens` API：多 provider 架构下 OpenAI/本地模型没有对等接口，且每轮多一次网络往返；tiktoken 离线、可重复、对所有 provider 统一。

**Tool turn（工具轮次）**：
对话历史中最小不可分割的单元：一条 `assistant`（含 `tool_calls`）消息 + 紧随其后的所有 `tool_result` 消息。它既覆盖了既有 `_truncate_history` 的"tool_use/tool_result 配对保护"约束（Anthropic API 要求两者成对出现），又是压缩的天然单元——一次压缩以若干个 Tool turn 为一组压成一段摘要，不会把一个完整的"调用→结果→决策"推理过程腰斩。
_Avoid_: 配对（pair）——那只描述结构约束，没表达"压缩单元"语义。

**Compaction（压缩）**：
当 Token budget 超过低水位时，把最旧的一批 Tool turn 调用 LLM 压成一段摘要、插回历史头部，使总 Token 回落到高水位以下的操作。采用**双水位线主动压**：不等撞墙才压（否则摘要调用本身要带被压轮次、可能自撞窗口），而是在"还有余量"时主动压一批。与既有按消息条数裁剪的 `_truncate_history`（保留作兜底）相对——后者只丢弃不总结、不知道 Token 数。

**Compactor（压缩器）**：
独立组件（`src/koda/agent/compactor.py`），封装 Token 计数 + 按工具轮次分组 + 调用 provider 生成摘要 + 插回历史。作为可选依赖注入 `AgentLoop`（与 `prompt_composer`、`permission_engine` 同为可选注入风格）。**仅主 Agent 注入**——子 Agent 是独立 AgentLoop 且历史结束即丢，给它压缩等于白做一次摘要调用；子 Agent 走默认不压缩路径。

**Compaction summary（压缩摘要）**：
压缩产物，以**单条 `role=user` 消息**形态插在 system 之后、近期原始历史之前，内容形如"[过往会话摘要] …"。采用**单条滚动**：再次压缩时把"旧摘要 + 新被压轮次"一起重新压成一条新摘要、覆盖原位，而非累积多条。角色定为 user 而非 system，是为满足 Anthropic API"首个非 system 消息必须是 user"的硬约束，且不与 PromptComposer 管辖的 messages[0] system 冲突。

**Compaction summary content（压缩摘要内容规范）**：
摘要须保留五类信息：用户原始意图与约束、已做出的关键决策及理由、已读改过的文件与要点、未完成事项/下一步、当前遇到的错误与假设。由独立的摘要提示词（一个不走 PromptComposer、专供摘要调用使用的 `SystemPrompt`）约束。专为"长任务失忆后能接着干"设计——纯过程叙事或纯事实清单都会丢失"为什么"与"还没做什么"，导致重入后重复已做步骤。

**Compaction fallback（压缩降级）**：
摘要那次 LLM 调用失败（网络错、限流、空返回）时的降级策略：记一条警告后**按 Token 硬裁**——从最旧 Tool turn 开始直接丢弃（不生成摘要），直到降到高水位以下。丢记忆但不崩、能继续跑。与既有 `_truncate_history` 同源（都是丢不总结），作为 Compactor 失败时的兜底。

**Context（歧义术语）**：
在 Koda 语境下 "Context" 至少三义：① **Model Context Protocol** 的 Context（MCP 协议名，外部能力来源）；② 提示词层的 `SessionContext`（拼提示词时所需的 tools + user_input 上下文）；③ 上下文压缩的 Context（对话历史所占的模型上下文窗口，见 Context window）。三者同名但不同物，必须根据上下文区分。新增压缩能力时刻意用 **Compaction** 系列命名（Compactor / Token budget / Compaction summary），回避用 "Context" 单独指代"消息历史管理"，以免与①②混淆。
_Flagged ambiguity_: "context" 在 Koda 三个子系统中指代不同东西，是最易混淆的术语。

## Skill 技能包

**Skill（技能包）**：
一个自包含的"专家怎么做某类工作"的固化指令包，形态是一个目录 `<name>/SKILL.md`。frontmatter 仅声明 `name` 与 `description`，正文是纯 markdown 指令、不做变量替换、不带辅助文件。它不是工具、不是 prompt 模板、不是 MCP 能力——而是 LLM 在判断"当前任务与某类工作相关"时**按需拉取**的方法论注入。与 **MCP server**（运行期动态发现的外部能力）、**Prompt**（PromptComposer 拼接的内部模板）三者各自独立、刻意分叉，是 Koda 的第三套能力来源。当本上下文单说"skill"时，默认指这一类。
_Avoid_: 插件、扩展、plugin、extension——这些词暗示"可执行代码/动态加载"，而 skill 是静态 markdown 指令。

**Progressive disclosure（渐进式披露）**：
skill 系统的核心设计哲学：LLM 平时只看到所有 skill 的"名字 + 一句话描述"清单（始终在 system prompt 里、token 成本低），判断与当前任务相关时才调 `read_skill` 拉取完整正文注入上下文。它解决"专家指令很多但全塞 system 会撑爆窗口"的矛盾——与 Compaction（管窗口的主动压缩）理念呼应：都不一次性塞满、按需取舍。清单始终在场、正文按需拉取，是渐进披露的两半。

**SKILL.md（技能包文件）**：
单个 skill 的载体文件，位于 `<skills 根>/<name>/SKILL.md`。YAML frontmatter 仅取 `name`（必填、kebab-case）与 `description`（必填、一句话、写给 LLM 判断相关性用）两个字段，其余字段一律忽略。正文是纯 markdown 专家指令，**不做 `{{variable}}` 变量替换、不调 `render()`**——skill 的设计哲学是自包含指令，参数化会破坏自包含性。`name` 必须与所在目录名一致，不一致则报错跳过（与 `~/.claude/skills/` 生态惯例对齐，避免"目录名与 frontmatter 名二义"）。
_Avoid_: 把它和 Koda 的 `PromptTemplate`（支持 `{{variable}}`、走 `render()`）混为一谈——两者形态相似但接入路径与变量语义完全不同。

**Skill directory（skill 目录）**：
约定式扫描的两个根目录：项目级 `.koda/skills/` 与用户级 `~/.koda/skills/`。每个子目录是一个 skill，子目录名即 skill 名、其下必须有 `SKILL.md`。无需配置声明——目录里有就算（与 `~/.claude/skills/` 生态对齐、与 MCP 双层 `.koda/mcp.json` + `~/.koda/mcp.json` 的"项目级覆盖用户级"先例对齐）。同名 skill 项目级覆盖用户级并记一条 info 日志。与 MCP 配置的"显式 JSON 声明"刻意分叉——skill 是"丢目录即可"的零配置约定。

**SkillRegistry（skill 注册表）**：
扫描两个 Skill directory、解析 SKILL.md frontmatter、生成 skill 清单文本并维护 `name → SKILL.md 路径`映射的组件（`src/koda/skills/registry.py`），对齐 `MCPRegistry`（启动期发现）与 `ToolRegistry`/`PromptRegistry`/`CommandRegistry`（基类 + 注册表）范式。在进程启动时、首轮 LLM 调用前**扫一次**，进程内不热重载（skill 是静态本地文件、无运行期变化源）。逐个 skill 独立扫描：坏的 SKILL.md（缺字段、name 与目录名不一致、frontmatter 解析失败）跳过并记警告、不拖垮其他（与 MCP "失败 server 不拖垮其他"理念一致）。无 skill 时清单文本为空、`name→路径`映射为空。
_Avoid_: 把它和 `PromptRegistry` 混淆——SkillRegistry 扫磁盘建映射、PromptRegistry 管内存里的模板对象，两者数据来源与生命周期不同。

**Skill index（skill 清单）**：
SkillRegistry 生成的、注入 system prompt 的文本，由**一段元指令 + 逐行 `- {name}: {description}`**组成，按 `name` 字母序、无分组无修饰。元指令告诉 LLM "以下是可用 skill、判断与任务相关时调 `read_skill(name)` 读正文"。它始终在 system prompt 里（始终在场），token 成本仅各 skill 的 name+description 之和。无 skill 时整段不注入（连元指令都不出现）——不宣称在场、避免 LLM 盲调。计入 Compaction 的 Token budget（属 system 一部分）但**不参与压缩**——system 每轮重拼、不在 Compactor "被压 Tool turn"范围。

**read_skill（skill 读取工具）**：
Koda 内置只读工具（`src/koda/tools/read_skill.py`），对齐 `read_file`/`read_resource`（MCP）。参数 `name`（必填、string），返回该 skill 的 SKILL.md 正文 markdown；name 不存在时返回错误文本、不抛异常（与 `read_file` "错误也返回字符串"风格一致）。只读归类：accept-edits / plan 模式下放行、仅 Ask permissions 下确认；只读判定复用 MCP 的 `readonly_judge` 机制（与 `read_resource` 同列进内置只读集合）。仅当 SkillRegistry 扫到至少一个 skill 时才注册进 `ToolRegistry`——无 skill 时不注册、与清单同生同灭（对齐 MCP "无 enabled server 不注册 MCP 工具"）。子 Agent 的工具子集也包含 `read_skill`。

**Skill content（skill 正文）**：
`read_skill` 返回的 SKILL.md 正文，作为 `tool_result` 进对话历史。与 `read_file` 的返回**同等对待**：计入 Token budget、作为 Tool turn 的一部分**正常参与 Compaction 压缩**、被压成摘要的一部分。不新增"用过哪些 skill"作为 Compaction summary 的保留项——skill 正文可重新 `read_skill` 拉回、非易失，不需特权保留（保持五类摘要定义稳定）。skill 是"怎么做"的方法论（可重新拉）、不是"做了什么"的事实（必须留摘要），这是不给它特权保留的依据。

**SkillSlash command（/skill 命令）**：
内置 Slash command（`src/koda/commands/builtin.py`），行为对齐 `/mcp`：无参时列出 skill 清单（`CommandResult(action="handled")`、自行打印、不进 LLM），有参时拉取指定 skill 正文后 `CommandResult(action="inject", text=...)` 把正文送进 `loop.run()`。不与 `/plan`、`/implement` 等 command trigger 名冲突（属 ADR 0003 的命名约定约束）。无 skill 时仍注册但无参提示"无可用 skill"——给用户一个不靠 LLM 自主判断的显式查看/调用入口。

**Skill vs MCP vs Prompt（三套能力来源分叉）**：
Koda 有三套刻意分叉的"能力来源"，各自独立、接入路径不同、不互相吞并：
- **MCP server**：运行期动态发现的**外部**能力（Tools/Resources/Prompts 三原语），走 MCPClientSession 懒连接、`mcp__{server}__{tool}` 命名。是"外部进程暴露的 callable"。
- **Prompt**：PromptComposer 拼接的**内部**提示词模板（SystemPrompt/TaskPrompt/ToolPrompt），走 PromptRegistry + `{{variable}}` render。是"拼 prompt 用的可参数化文本块"。
- **Skill**：约定式扫描的本地 markdown 指令包，走 SkillRegistry + `read_skill` 按需拉取。是"LLM 判断相关时才读的专家方法论"。

三者同名相近却不同物。skill 不注册进 `PromptRegistry`（不走 render）、不注册进 `ToolRegistry` 当 callable（read_skill 是拉取入口、skill 本身不是工具）、不进 MCP 体系（不是外部进程）。这一分叉延续 Koda 已有的"同名不同物"术语传统（Prompt vs MCP Prompt template、Compaction vs Context、Slash command vs command trigger）。详见 ADR 0004。
_Flagged ambiguity_: "能力/feature"一词在 Koda 里至少指这三套来源之一，必须根据上下文区分；"skill" 也不等于"插件/扩展"，后者暗示可执行代码、skill 是静态指令。

## Worktree 编排

**Worktree（工作树）**：
一个 Git 仓库的附加签出目录，共享同一 `.git` 但有独立的工作文件与可绑定的独立分支。Koda 直接复用 Git 原生 `git worktree`，不在内部模拟版本控制——Koda 是 worktree 的**编排者**（创建/列举/切换/删除），不是版本控制实现。当本上下文单说"worktree"时，默认指这一类。
_Avoid_: 把它和"子 Agent"（独立上下文的 Agent 循环）混为一谈——两者正交：子 Agent 可跑在任意 worktree 里，worktree 可无子 Agent 独立存在。

**Worktree tool（worktree 工具）**：
Koda 内置工具（对齐 `spawn_agent` 的 Tool 形态），暴露四个动作：`add`（创建）、`list`（列举）、`goto`（切换活跃 worktree）、`remove`（删除）。由 LLM 在干活时自主调用、用于把子任务隔离到独立分支+工作目录。与 `/worktree` Slash command 并存——前者 LLM 用、后者用户手动用，对齐 `read_skill`+`/skill` 的范式。`/worktree` 采**子命令式**（无参=list；`/worktree add <path> [--branch b]`；`/worktree goto <path>`；`/worktree remove <path>`），不走 `/mcp` 的 key=val、也不靠形态隐式推断动作——四个动作无歧义。`goto`/`remove`/`add` 的 `<path>` **以路径标识**（与 Worktree root 一致，不用 git worktree 名称），相对路径**以 koda 启动 cwd 为基准**、不以当前活跃 worktree——避免"goto 后基准被改"的顺序依赖陷阱。工具描述里**点破 git worktree 的语义**："worktree 共享 `.git`、各自分支，`execute` 跑 git 提交落在该 worktree 绑定的分支、主 worktree 看不到工作文件变化"——是 LLM 正确使用 worktree 的前提。

**Worktree permissions（worktree 权限谱）**：
四个动作在既有四车道权限体系（`PermissionEngine` + Sandbox + Blacklist + HITL）下的分类：`list` 纯读、accept-edits/plan 下自动放行（仅 Ask 确认）；`add`/`goto` 属编排常规动作、不覆盖现存文件，accept-edits 下自动放行（与"写入边界外需确认"按 worktree add 越界为正常用法的例外处理）；`remove` 删目录、属破坏性动作，accept-edits 下仍走 HITL。Plan mode 下破坏性动作（`remove`）按 Plan step 批准后执行、Bypass 全放行只记日志、Ask 全确认。该谱必须在 `PermissionEngine` 里显式登记 `worktree`/`worktree_remove` 工具名（对齐 MCP 集成时的"外部工具权限缺口"——机械硬编码只认内置工具名、未知名默认 ALLOW——worktree 工具新内置，不作登记即漏）。
_Flagged ambiguity_: `add` 在仓库外创建越界、却 accept-edits 自动放行——表面违背"越界写需确认"，实为 worktree 越界创建的正常用法、由 Sandbox expansion 替换式收口其后续写入。读代码者会困惑，详记于 ADR。

**Active worktree（活跃 worktree）**：
一个会话状态字段：当前 Agent "站在哪里"。后续 `read_file`/`write_file`/`execute` 等文件类工具**以它为基准 cwd**拼路径。它是**软状态**——不调 `os.chdir` 改 koda 进程自己的当前目录，只被工具派发层读取。`goto` 动作即设置该字段。初始值为 koda 启动时的工作目录（即主 worktree）。**作用域服务主 Agent**：全 koda 进程一份活跃状态供主 Agent 用；并行子 Agent 默认继承它，但 `spawn_agent` 透传可选 `cwd` 的子 Agent 脱离活跃状态、各自绑 cwd 干活（每子 Agent 一套绑 cwd 的工具实例），从而支持多 worktree 并行隔离、避免并发 `goto` 互相覆盖。
_Avoid_: 把它和"Sandbox 根"混为一谈——Sandbox 根是文件操作的安全边界，活跃 worktree 是工具的基准 cwd；两者职责不同、且都可在运行期变化。

**Worktree root（worktree 根）**：
一个 worktree 在磁盘上的工作目录路径。`add` 时由参数指定、`goto` 时成为活跃 worktree、`remove` 时被销毁。`add` 允许建在仓库外（git worktree 惯例），但删除任一 worktree 不会动其他 worktree 的文件。

**Sandbox expansion（Sandbox 边界扩张，替换式）**：
引入 worktree 后 Sandbox 根从"启动期一次算定的静态边界"变为**会话内可变的替换式边界**：`goto` 某个 worktree 后，该 worktree 的 Worktree root 成为当前 Sandbox 根，原仓库根（主 worktree）**永远保留在允许集内**。边界是**替换式**——只有"当前活跃 worktree 根 + 原仓库根"构成当前 Sandbox 根集，离开一个 worktree 即收回其根、不再常驻（goto 过/创建过都不累加，只跟当前活跃者走）。这与 git worktree 允许仓库外创建的用法相容：活跃 worktree 内的写文件操作不再因"落在原仓库根外"而被判越界。
_Flagged ambiguity_: Sandbox 从此是"可变、替换式收敛"的概念，与原静态语义不同——读 `sandbox.py` 的人会疑惑为何 goto 能动边界，详记于 ADR。

**Worktree remove guard（活跃 worktree 删除守卫）**：
`remove` 的目标若恰好是当前活跃 worktree，**直接拒绝并提示"先 goto 别处"**——避免隐式搬动 Agent 位置，删除动作的因果由 LLM/用户显式承担。git 原生本就要求删当前所在 worktree 前先离开它，此守卫是对该约束的强化体现。

_Flagged ambiguity_: 引入 worktree 后，Koda 已有"子 Agent"（`spawn_agent`，独立上下文的并行 Agent 循环）概念与新"worktree"（独立工作目录）概念**正交但易混**。判据：子 Agent 切上下文、worktree 切工作目录；二者可叠加——子 Agent 可跑在某 worktree 里。本次通过给 `spawn_agent` 加可选 `cwd` 透传**支持并行隔离**：带 cwd 的并行子 Agent 各自一套绑 cwd 的工具实例、不读会话级活跃状态，从而多 worktree 并行不互相覆盖；不传 cwd 的子 Agent 仍默认继承活跃 worktree。详见 ADR 0006。

## Example dialogue

> 开发者：Koda 现在运行在 Plan mode，它想执行一条不在已批准计划里的 `execute` 命令，会怎么样？
>
> 领域专家：它会暂停并请求确认。Plan mode 下，Agent 只能做计划里允许的动作，任何偏离都要重新拉人确认。
>
> 开发者：如果用户切换成 Accept edits，`execute` 还会问吗？
>
> 领域专家：会。Accept edits 自动放行的是文件编辑类操作；`execute` 属于可能破坏系统的动作，仍然要走 HITL。
>
> 开发者：黑名单和权限模式是什么关系？
>
> 领域专家：黑名单是底线。即使在 Bypass permissions 下，黑名单也只是从“拦截”降级为“记录并警告”；在 Ask permissions 下，黑名单命中的命令会被直接拒绝或强制确认。
>
> 开发者：我接了个 GitHub MCP server，它暴露一个 `create_pull_request` 工具，在 accept-edits 下会被自动放行吗？
>
> 领域专家：不该被放行。但旧版 PermissionEngine 只认内置工具名，未知名字默认 ALLOW——这就是外部工具权限缺口。集成时必须让外部工具默认走 CONFIRM，而不是默认放行。
>
> 开发者：那 MCP 配置为什么用 JSON，policy 用 YAML？
>
> 领域专家：故意的。MCP server 清单要能直接抄 Claude Code / Cursor 的配置，那个生态是 JSON；policy 是 Koda 私有的，YAML 可读性更好。用生态格式换兼容性，值得这个分叉。
>
> 开发者：Koda 跑长任务，历史越来越长，它怎么不撞 Context window？
>
> 领域专家：靠 Compaction。Compactor 每轮调用前数 Token——system、历史 messages、tools schema 三项一起算。总 Token 超过低水位（窗口的 60%）就主动压一批最旧的 Tool turn，调同一个 provider 生成一段 Compaction summary 插回头部，压到高水位（40%）以下。
>
> 开发者：为什么不等到快撞墙了再压？
>
> 领域专家：因为摘要那次 LLM 调用本身要把被压的 Tool turn 塞进去当输入。等撞墙才压，摘要调用自己就可能超窗口。双水位线就是留出余量，让压缩发生在"还安全"的时候。
>
> 开发者：那摘要要是调用失败了呢？历史已经很长了。
>
> 领域专家：走 Compaction fallback——记条警告，然后按 Token 硬裁，从最旧 Tool turn 直接丢，丢到高水位以下。丢记忆但不崩，能接着跑。摘要白做总比整个会话卡死强。
>
> 开发者：子 Agent 也压缩吗？它也有自己的历史。
>
> 领域专家：不压缩。子 Agent 是独立 AgentLoop，任务结束历史就丢。给它装 Compactor，万一触发压缩，摘要随子 Agent 结束而丢，白费一次调用。所以只在主 Agent 注入 Compactor。
>
> 开发者：文档里到处写"context"，到底指哪个？
>
> 领域专家：看上下文。MCP 那章的 Context 是协议名；提示词那章的 `SessionContext` 是拼 prompt 用的；压缩这章的 Context 指对话历史占的窗口。三者同名不同物，所以压缩能力我们故意叫 Compaction 不叫 Context management，避开混淆。
>
> 开发者：我在 REPL 敲 `/plan`，它是 Slash command 吗？为什么它不在 `CommandRegistry` 里？
>
> 领域专家：不是。`/plan` 是 command trigger——prompt 路由里 `MatchRule(command, "/plan")` 的触发词。REPL 派发器先查 `CommandRegistry`，没命中 `/plan`，就把输入原样送 `loop.run()`，由 PromptRouter 加载 `PLAN_PROMPT`。Slash command 框架只管 `/mode`、`/help`、`/mcp` 这类本地拦截命令，不碰 trigger。
>
> 开发者：那我要是给框架新注册一个叫 `/plan` 的 Slash command 会怎样？
>
> 领域专家：会遮蔽 trigger。派发器本地优先、命中即终止，`/plan` 会被你的新命令拦截执行、永远轮不到 prompt 路由，`PLAN_PROMPT` 就加载不到了。所以新增 Slash command 必须避开已占用的 trigger 名——这是分叉带来的唯一约束，靠命名约定维持。
>
> 开发者：我想给 Koda 加"专家怎么做某类工作"的指令包，比如"怎么做代码评审""怎么写迁移脚本"。我直接把它写成 TaskPrompt 注册进 PromptRegistry 不就行了？
>
> 领域专家：不合适。TaskPrompt 是拼 prompt 用的可参数化文本块、走 `{{variable}}` render、由 PromptRouter 按关键词/命令匹配后自动注入。而你要的是"LLM 判断相关时才读"的固化专家方法论——不该参数化、不该靠关键词猜、不该每次都注入。这是 Skill，是 Koda 的第三套能力来源，和 Prompt、MCP 平级但分叉。走 SkillRegistry 扫目录、`read_skill` 按需拉正文。
>
> 开发者：那 skill 清单不也是文本吗？为什么不塞进 PromptRegistry 当个 SystemPrompt？
>
> 领域专家：两个原因。第一，PromptRegistry 的 system 是单槽位——后注册的 SystemPrompt 会覆盖 `DEFAULT_SYSTEM_PROMPT`，结构上塞不进去。第二，语义上 skill 清单不是"身份/行为/全局约束"那种 system prompt，而是"有哪些专家可请"的目录。所以清单是拼进 `DEFAULT_SYSTEM_PROMPT.content` 的一部分、不是独立 prompt 类。
>
> 开发者：skill 一多，清单不就把 system prompt 撑大了？
>
> 领域专家：清单只放每个 skill 的 name + 一句话 description，几十个 skill 也才一两百 token。真正的成本在正文——而正文是 LLM 判断相关时才调 `read_skill` 拉的，不相关就不拉。这就是渐进披露：清单始终在场、正文按需拉取。跟 Compaction 一个思路——都不一次性塞满。
>
> 开发者：LLM 拉了某个 skill 的正文进历史，后来历史被压缩了，那个 skill 指令不就丢了吗？要不要在摘要里特别记"用过哪个 skill"？
>
> 领域专家：不用。skill 正文是 tool_result、跟 `read_file` 的返回同等对待、被压成摘要的一部分。不新增"用过哪些 skill"作为摘要保留项——因为 skill 随时可以再 `read_skill` 拉回来，是非易失的。要记的是"做了什么"的事实，不是"怎么做"的方法论。方法论重新拉即可。
>
> 开发者：子 Agent 也需要查 skill 吗？Compactor 不是说子 Agent 不注入吗？
>
> 领域专家：需要，这里和 Compactor 反着来。Compactor 不注入子 Agent，是因为子 Agent 历史结束即丢、给它压缩是白费一次摘要调用。但 skill 不一样——skill 清单 token 成本低、`read_skill` 是只读工具与子 Agent 允许的只读工具同列、子 Agent 干活时同样需要专家方法论。所以子 Agent 也注入清单 + `read_skill`。拉了正文随子 Agent 历史丢不算白拉——正文服务于那个子任务、任务完即足。
>
> 开发者：那 skill 跟 MCP server 不都是"给 LLM 加能力"吗？为什么不让 skill 也走 MCP？
>
> 领域专家：因为它们是两种东西。MCP server 是运行期动态发现的外部进程、暴露 callable 工具、走懒连接、`mcp__server__tool` 命名。skill 是静态本地 markdown 指令包、不是 callable、不走进程通信、`read_skill` 是拉取入口而非 skill 本身。把 skill 塞进 MCP 等于让一个"读文本文件"的需求背一整套 JSON-RPC 子进程协议，过度且错配。三套来源刻意分叉，详见 ADR 0004。
>
> 开发者：我想让 Koda 在一个分支上改、同时另一分支上跑测试，不用切来切去污染主工作目录。给它加 worktree 行吗？
>
> 领域专家：行，但 Koda 不自己实现版本控制——它直接调 git 原生 `git worktree`、只做编排：add/list/goto/remove 四个动作。LLM 自主调 Worktree tool，或你在 REPL 里 `/worktree add ../koda-test` 手动建。两者操作同一份 WorktreeManager 状态、对齐 `read_skill`+`/skill` 的范式。
>
> 开发者：add 建在仓库外面了，可 Sandbox 根不就是 Git 仓库根吗？那 worktree 里的文件操作不就被判越界？
>
> 领域专家：这正是引入 worktree 要解决的核心。goto 进那个仓库外 worktree 后，它的根 + 永远保留的原仓库根构成了当前 Sandbox 根集——这是替换式，离开那个 worktree 即收回、只跟当前活跃者走。所以 worktree 内写文件不再算越界，git worktree 越界创建的正常用法得以保留。代价是 Sandbox 从启动期一次算定的静态边界变成了会话内可变边界，所以单独写了一条 ADR。
>
> 开发者：我要把当前正站着的 worktree 删掉呢？
>
> 领域专家：会被拒绝、提示你先 goto 别处。remove 删目录是破坏性动作、accept-edits 下本来就要 HITL 确认；删到恰好是当前活跃的那个，更直接拒绝——避免偷偷把 Agent 的位置搬走。git 原生本来也要求删当前 worktree 前先离开它，这条守卫只是强化了这个约束。
>
> 开发者：我 spawn 了三个子 Agent 并行干，想一个落 worktree A、一个落 B、一个落 C，互不踩。能行吗？
>
> 领域专家：能——靠 `spawn_agent` 加的可选 `cwd` 参数。带 cwd 的并行子 Agent 在构造期各拿一套绑了该 cwd 的 `read_file`/`write_file`/`execute`、不读会话级活跃状态，三个子 Agent 各跑各的 worktree、互不 `goto` 覆盖。不传 cwd 的子 Agent 仍默认继承活跃 worktree。隔离是显式选项——你不传 cwd 就跟以前一样、传了才隔离。代价是 spawn_agent schema 改了、要为带 cwd 的子 Agent 各造一套工具实例，所以专门写了 ADR 0006。活跃 worktree 这个会话状态本身仍只服务主 Agent、子 Agent 只是默认继承它。
>
> 开发者：在 worktree A 里 execute 跑了 git commit，为什么主 worktree 看不到我改的文件？
>
> 领域专家：因为 worktree 共享 `.git`、各自分支。A 绑定的是分支 X，提交落到 X 的历史里；主 worktree 在分支 Y 上、工作文件自然没有你那套改动。这是 git worktree 的正常行为、不是 bug——所以 Worktree tool 的描述里把这条语义点破了，是 LLM 正确用 worktree 的前提。
>
> 开发者：我在 REPL 敲 `/worktree`，怎么增删切？
>
> 领域专家：子命令式——`/worktree` 啥也不带就列清单；`/worktree add ../koda-test --branch feat-x` 建一个绑定 feat-x 的 worktree；`/worktree goto ../koda-test` 切过去；`/worktree remove ../koda-test` 删。不走 `/mcp` 那套 key=val，也不靠路径形态隐式猜动作——四个动作各自一个子命令、无歧义。
>
> 开发者：`../koda-test` 是相对谁？
>
> 领域专家：相对 koda 启动时的 cwd，不是相对你当前站的活跃 worktree。这样刻意——若基准是活跃 worktree，你 goto 一次之后再 goto 的 `../` 就从新位置算、顺序一换结果不同、容易乱。固定成启动 cwd，绝对路径也不受影响，行为可预测。
