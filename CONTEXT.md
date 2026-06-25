# Koda 权限与信任边界

Koda 是一个命令行 AI Coding Agent。本上下文定义它在执行工具调用时如何根据用户信任等级决定是否需要人工确认、哪些操作必须被拦截，以及文件操作的安全边界在哪里。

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
