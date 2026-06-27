# worktree 并行隔离：spawn_agent 加可选 cwd 透传

worktree 与 `spawn_agent` 子 Agent 是两个正交概念：worktree 切工作目录、子 Agent 切上下文。两者可叠加——子 Agent 跑在某个 worktree 里。问题在于：多子 Agent 经 `spawn_agent` 并行跑时，若每个想要独立 worktree 隔离，WorktreeManager 的活跃 worktree 是会话级单实例、会被并发 `goto` 互相覆盖、产生状态竞争。

我们决定**支持并行隔离**，落法为：**`spawn_agent` 新增可选 `cwd` 参数透传给 `run_sub_agent`**。每个带了 cwd 的子 Agent 在构造期获得一套绑了该 cwd 的 `read_file`/`write_file`/`execute` 工具实例（每子 Agent 一套轻量实例，不动 AgentLoop 架构），以其 cwd 为基准、不读会话级活跃状态。主 Agent 仍用会话级活跃 worktree。

默认行为：`cwd` 完全可选——单 task 或并行 tasks、默认都走主 Agent 的活跃 cwd；LLM 需要并行隔离时显式传 cwd，隔离是显式选项而非强制门槛。这保留了 spawn_agent 既有所有默认行为，只多开一道隔离入口。

弃用的备选：
- **会话级单奔波、明确不支持并行隔离**（本 ADR 的前身方案）——最省事、不碰 spawn_agent，但废了 worktree 的最大卖点，被推翻。
- **活跃状态做成 Agent 连接与子 Agent 各一份的上下文局部作用域**——最彻底，但要改 WorktreeManager 内部状态管理 + AgentLoop 携带作用域，侵入过大，被弃。
- **在 read_file/write_file/execute 上加可选 cwd 由 LLM 每次显式携带**——不碰 spawn_agent，但隔离负担压给 LLM、易漏，且会话级活跃状态仍被并发覆盖，被弃。

代价：spawn_agent 工具 schema 改了（多一个可选 cwd），run_sub_agent 要按 cwd 为并行子 Agent 各造一套绑 cwd 的工具实例。会话级活跃 worktree 仍存——它服务主 Agent、子 Agent 默认继承；只有显式传 cwd 的子 Agent 脱离活跃状态去自己的 worktree 干活。