# Skill 作为第三套能力来源——与 MCP、Prompt 刻意分叉，不互相吞并

## 背景

Koda 已有两套"能力来源"：

- **MCP server**：运行期动态发现的外部能力，走 `MCPClientSession` 懒连接、`mcp__{server}__{tool}` 命名，暴露 Tools/Resources/Prompts 三原语。是"外部进程暴露的 callable"。
- **Prompt**：`PromptComposer` 拼接的内部提示词模板（`SystemPrompt`/`TaskPrompt`/`ToolPrompt`），走 `PromptRegistry` + `{{variable}}` `render()`、`PromptRouter` 按关键词/命令匹配。是"拼 prompt 用的可参数化文本块"。

引入 Skill 技能包系统后，需要决定它挂在这两套里的哪一套、还是自成一套。Skill 的语义是"LLM 判断与当前任务相关时才按需拉取的专家方法论"——形态是本地 markdown 文件 `<name>/SKILL.md`，frontmatter 仅 `name`+`description`，正文是纯指令、不做变量替换。这与 MCP（外部 callable）和 Prompt（可参数化模板）都不完全契合，存在被错误吞并进其中一套的风险。

## 决策

Skill 作为 Koda 的**第三套能力来源**，自成一套、与 MCP 和 Prompt 平级分叉、不互相吞并：

- **不并入 MCP**：skill 不走 `MCPClientSession`、不走 JSON-RPC 子进程协议、不注册成 `mcp__{server}__{tool}`。skill 是静态本地 markdown、不是外部进程暴露的 callable。
- **不并入 Prompt**：skill 不注册进 `PromptRegistry`、不走 `{{variable}}` `render()`、不被 `PromptRouter` 关键词匹配后自动注入。skill 正文不该参数化、不该靠关键词猜何时注入、不该每次都注入。
- **自成一套**：走 `SkillRegistry` 约定式扫描两个目录（`.koda/skills/` + `~/.koda/skills/`）、生成清单注入 system prompt、LLM 调内置只读工具 `read_skill(name)` 按需拉正文。`read_skill` 是拉取入口、skill 本身不是工具。

三者的接缝：skill 清单拼进 `DEFAULT_SYSTEM_PROMPT.content`（属 system 的一部分、不是独立 prompt 类——因 `PromptRegistry` 的 system 是单槽位、独立注册会覆盖默认 system）；`read_skill` 注册进 `ToolRegistry`（与 `read_file`/`read_resource` 同构的只读工具）；`/skill` 注册进 `CommandRegistry`（与 `/mcp` 同构的 Slash command）。三个组件分落三个既有包，但发现/解析逻辑自成 `src/koda/skills/` 包。

## 理由

- **三者语义本质不同，强行合并会错配**：MCP 的成本是"运行期进程通信 + 协议握手"，用来加载"读本地 markdown 文件"是过度且错配；Prompt 的语义是"拼 prompt 用的可参数化文本块"，而 skill 的设计哲学是"自包含、不参数化、不每次注入"，塞进 PromptRegistry 会被 `render()`/`PromptRouter` 机制错误驱动。各自独立、各按自己的语义演进，比强行统一更清晰。
- **延续 Koda 已有的"同名不同物、刻意分叉"术语传统**：Koda 已有多处分叉（Prompt vs MCP Prompt template、Compaction vs Context、Slash command vs command trigger）。Skill vs MCP vs Prompt 是同一传统的第四处——"能力/feature"在 Koda 里至少指这三套之一，分叉让每套有自己的命名与接入路径，避免"能力"一词的语义坍缩。
- **渐进披露需要独立的加载机制**：skill 的核心是"清单始终在场、正文按需拉取"。这一加载模式既不同于 MCP（懒连接、首次调用才建会话）、也不同于 Prompt（每次拼 prompt 时按匹配注入）。它需要 SkillRegistry 启动时扫一次建映射 + `read_skill` 工具按需拉正文——这套机制不属于任何已有范式。
- **复用既有"基类 + 注册表"范式零成本**：SkillRegistry 对齐 `MCPRegistry`（启动期发现）、`read_skill` 对齐 `read_file`/`read_resource`（只读工具）、`/skill` 对齐 `/mcp`（Slash command 列/调）。自成一套不意味着全部新造——发现/工具/命令三处各自复用既有范式，只有"扫描 markdown + 生成清单"是 skill 独有的新逻辑。

## 考虑过但拒绝的方案

- **skill 走 MCP（写一个本地"skill MCP server"）**：单一能力来源、架构更"整齐"。但代价是让一个"读本地文本文件"的需求背一整套 JSON-RPC 子进程协议——启动子进程、握手、`tools/list`、`tools/call`，全是无意义开销。且 skill 不是 callable、`mcp__{server}__{tool}` 命名对 skill（按名字拉一段 markdown）语义错配。拒绝。
- **skill 并入 Prompt（作为 SystemPrompt/TaskPrompt 注册）**：复用 `PromptRegistry`/`render()`/`PromptRouter`。但三条硬伤：(1) `PromptRegistry` 的 system 是单槽位、独立 SystemPrompt 会覆盖 `DEFAULT_SYSTEM_PROMPT`，结构上塞不进；(2) skill 正文不该 `{{variable}}` 参数化、`render()` 机制多余；(3) `PromptRouter` 的关键词/命令匹配是"猜何时注入"，与"LLM 自主判断相关性后拉取"的渐进披露原意相悖——skill 一多就误注。拒绝。
- **skill 作为 Tool 注册进 ToolRegistry（每个 skill 是一个 callable 工具）**：让 LLM 直接"调用某 skill"。但 skill 不是动作、是方法论，"调用"的语义应是"读它的指令"而非"执行它"。把每个 skill 注册成工具还会让 ToolRegistry 工具数随 skill 数线性膨胀、每个都占 schema token、违背渐进披露（清单才该常驻、正文不该常驻）。正确形态是单个 `read_skill(name)` 工具按名字拉正文。拒绝。

## 后果

- Koda 有三套独立的能力来源，未来读者若期望"所有能力都走 MCP"或"所有指令都走 PromptRegistry"，会困惑。这正是本 ADR 要记录的"为什么"：三者语义不同、刻意分叉。CONTEXT.md 的 Skill 技能包节显式标注这一分叉。
- 三套来源各有各的发现/加载机制（MCP 懒连接、Prompt 每轮拼、Skill 启动扫一次 + 工具拉取），认知成本是分叉的代价。但每套机制都对自己的语义最优、且复用既有范式，没有为"统一"付出错配代价。
- skill 不注册进 `PromptRegistry`、不出现在 `/help` 的命令清单外的任何 prompt 索引里——用户只能通过 system prompt 里的清单或 `/skill` 命令发现 skill。这是分叉带来的可见性约束，靠清单始终在场 + `/skill` 命令缓解。
- 新增能力来源时，需先判断它属于哪一套：外部 callable → MCP；拼 prompt 的可参数化文本 → Prompt；LLM 按需拉取的固化方法论 → Skill。这一判定是分叉带来的设计纪律。
