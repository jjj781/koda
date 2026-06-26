# 压缩摘要用主对话的同一 provider 生成，而非独立压缩 provider

## 背景

Compaction 触发时需要调用 LLM 把一批 Tool turn 压成摘要。Koda 当前 provider 是用户在 CLI 选定的单一 provider，没有"副 provider"概念。摘要是一次性、无工具、纯文本返回的调用。

## 决策

摘要调用复用主对话的同一 provider，走 `provider.chat(summary_messages, tools=[])`——`AbstractProvider.chat` 本就支持不传 tools，无需给 provider 层加新方法。不为压缩引入独立的"压缩 provider"配置。

## 理由

- **零新依赖、架构最简**：不增加 provider 配置链路，CLI / config 无需新增字段，与 Koda"渐进但一次性落地"的设计原则一致。
- **provider 层无需改动**：`AbstractProvider.chat(messages, tools=[])` 已支持无工具调用；ReAct provider 在 `tools=[]` 时透传、不会用 ReAct 提示污染摘要 system——路径天然安全。
- **摘要调用要带被压轮次是固有成本，与用哪个 provider 无关**：即便用独立便宜模型，那次调用仍要把被压 Tool turn 塞进去当输入。双水位线主动压已保证压缩发生在"还有余量"时，主 provider 跑摘要不会自撞窗口。

## 考虑过但拒绝的方案

- **独立压缩 provider（默认指向更便宜/更快的模型如 Haiku）**：成本更低、不占主对话上下文，但多一条 provider 配置链路，CLI / config 要加字段，v1 引入过重。留作后续优化——Compactor 通过 provider 入参注入，未来加副 provider 时只改注入点、不动 Compactor 内部。
- **规则提取（不调 LLM，只保留 tool_call 名+参数、丢弃 tool_result 正文、保留 assistant 文字结论）**：零调用零成本，但会丢失"为什么这么做"的语义，摘要质量差，长任务失忆后重入易重复已做步骤。与"五要素决策型摘要"的内容规范冲突。

## 后果

- 摘要消耗主 provider 的额度与延迟，长任务下是一笔实在开销（被压轮次越多次调用越大）。这是为架构简洁付出的代价。
- 若后续要降本，注入点已隔离：把 Compactor 构造时的 provider 换成副 provider 即可，Compactor 与 AgentLoop 主循环代码都不用改。
