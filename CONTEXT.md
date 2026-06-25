# Koda 权限与信任边界

Koda 是一个命令行 AI Coding Agent。本上下文定义它在执行工具调用时如何根据用户信任等级决定是否需要人工确认、哪些操作必须被拦截，以及文件操作的安全边界在哪里。

随着 MCP（Model Context Protocol）集成，本上下文也覆盖 Koda 如何把外部 MCP server 暴露的能力接入自身的工具/资源/提示词体系，以及这些外部能力如何穿过既有的权限边界。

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
