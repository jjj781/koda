# 用 tiktoken 本地估算 Token，而非 provider 原生 count_tokens

## 背景

Koda 要装上下文压缩（Compaction）能力，需要实时知道当前对话历史占了多少 Token，以便在逼近 Context window 时触发压缩。Koda 是多 provider 架构（Claude / OpenAI / ReAct 包装本地模型）。

## 决策

引入 tiktoken 在本地估算 Token 数，作为统一的 Token counter，对所有 provider 通用。不调用 provider 原生的 `count_tokens` API。

## 理由

- **多 provider 统一**：OpenAI 和本地模型没有与 Anthropic `count_tokens` 对等的稳定接口，逐 provider 各写一套计数链路成本高、且 ReAct 包装层会叠加复杂度。tiktoken 一套覆盖所有 provider。
- **离线可重复**：不依赖网络，每次计数零延迟，可在每轮调用前无负担地跑。`count_tokens` API 每轮多一次往返，长任务下显著拖慢。
- **可接受的不精确**：tiktoken 对 Claude 模型是近似计数（Claude tokenizer 不公开，偏差通常 5–15%）。Compaction 用双水位线（低 60% / 高 40%）留出足够缓冲带，这个量级的偏差不会导致误判——水位线设计本就为容忍估算误差。

## 考虑过但拒绝的方案

- **provider 原生 `count_tokens`**：准确但每轮一次网络往返、延迟高，且无法统一多 provider。
- **字符数粗估**（约 1 token ≈ 4 字符英文 / 1.5 字符中文）：零依赖最快，但代码、JSON Schema、tool_result 正文差异极大，误差可能超 30%，在 MCP 接入后 tools schema 上千 Token 时会严重偏低、导致"以为还安全"实际已撞墙。

## 后果

- 换模型时 Token counter 不需要改（tiktoken 通用），但 Context window 值要由 provider 自报（`provider.context_window`）。
- 若未来某 provider 暴露了高准确度且低延迟的 `count_tokens`，可按 provider 覆盖 tiktoken，接口已在 Token counter 层隔离。
