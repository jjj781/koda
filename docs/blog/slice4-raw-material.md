# Slice 4 实施过程原始素材

## 起点

用户已经用 Python 写了一个命令行 AI Coding Agent（Koda2），完成了前三个切片：
- Slice 1: 项目骨架 + Claude provider + 文本 REPL
- Slice 2: Tool 抽象 + 核心四工具 + Agent 循环
- Slice 3: Rich 终端 UI + 流式输出

接下来要做 Slice 4：多 LLM provider 支持（Claude / OpenAI / local）。

## 第一步：Review 实施计划

用户让 review `2026-06-17-koda2-implementation.md` 和 `2026-06-17-koda2-design.md` 中 Slice 4 的部分。

通过对比当前已落地的代码，发现文档里有多个会阻塞实施的 bug：

1. `renderer.render_text(response)` 在文档里被调用，但 `RichRenderer` 根本没有这个方法。
2. OpenAI 测试用例把 dict 直接放进 `tool_results`，但实现期望 `ToolResult` 对象。
3. `local` provider 既被强制要求 `OPENAI_API_KEY`，又在构造时允许默认 `"not-needed"`，逻辑矛盾。
4. `config.py` 更新时删掉了已有的 `anthropic_base_url`，`create_provider` 也不传 `base_url` 和 `model` 给 Claude，造成回归。
5. ReAct prompt 缺少参数 schema，本地模型容易猜错参数。
6. OpenAI 适配器文档里没有说明是非流式实现。

修正后提交：`docs: 修正 Slice 4 实施计划中的阻塞问题与配置回归`。

## 第二步：开始实施 Slice 4

使用 `subagent-driven-development` 技能：每个任务派独立子 Agent 实现，然后依次过 spec review 和 code quality review，不通过就修到通过为止。

### 任务 4.1：OpenAI Provider Adapter

初始实现：`_to_openai_messages`、`_to_openai_tools`、`_from_openai_response`、`OpenAIProvider.chat()`。

Spec review：通过。

Code quality review：REQUEST_CHANGES。问题包括：
- 缺少 `chat_stream()`，与 Claude 体验不一致。
- `_from_openai_response` 没有处理 `json.JSONDecodeError`。
- 测试覆盖太浅。
- `base_url` 无条件传给 `AsyncOpenAI`，与 ClaudeProvider 风格不一致。
- 空 content 没有归一化为 `None`。

修复后 re-review：又发现 `chat_stream` 里直接访问 `chunk.choices[0]` 和 `tc.function.*`，可能 `IndexError` / `AttributeError`。

再修复：加 `if not chunk.choices: continue` 和 `if tc.function:` 保护。

最终通过，测试 11 passed, 1 skipped。

### 任务 4.2：ReAct Fallback Adapter

实现：用 system prompt 教无原生 tool calling 的模型按 `<tool_call>{...}</tool_call>` 输出，解析成 `ToolCall`。

Spec review：通过。

Code quality review：REQUEST_CHANGES。问题包括：
- 没有 `ReActProvider.chat()` 的异步测试。
- `tools` 为空时仍注入 ReAct prompt。
- `name` 缺失会抛 `KeyError`。
- `args` 非 dict 时处理不当。

修复后通过。

### 任务 4.3：CLI Provider 切换

实现：扩展 `config.py`，在 `cli.py` 加 `--provider` / `--model` 参数和 `create_provider()` 工厂函数。

Spec review：NO。关键 bug：`config.get("model", "claude-3-5-sonnet-20241022")` 因为 `load_config` 把 `model` 默认设成 `""`，所以永远返回空字符串，导致 Claude 请求 model 为空。

Code quality review：REQUEST_CHANGES。问题还包括：
- `local` 分支内重复导入 `OpenAIProvider`。
- 缺少 CLI 测试。
- `local` 默认 `openai_base_url` 是官方地址，容易误连 OpenAI API。

修复：
- Claude model 用 `or` 回退：`config["model"] or "claude-3-5-sonnet-20241022"`。
- 删除重复导入。
- 新增 `tests/test_cli.py`。
- `local` provider 检查 base_url，如果是默认官方地址或空，返回 None 并提示必须设置 `OPENAI_BASE_URL`。

## 第三步：运行时发现 Bug

用户配置 OpenAI API 后运行，程序仍提示设置 `ANTHROPIC_API_KEY`。原因是默认 provider 是 `claude`，需要在 `.env` 里加 `KODA_PROVIDER=openai` 或命令行 `--provider openai`。

随后用户反馈：每次问题回答两遍。

排查：`AgentLoop` 对 Claude/OpenAI 走 `chat_stream()`，token 已经通过 `RichRenderer.stream_live()` 实时输出；但 `cli.py` 在 `loop.run()` 返回后又 `print(f"\n{response}")` 把最终内容再打一遍，导致重复。

修复：抽出 `_print_response(provider, response)` helper：
- provider 有 `chat_stream`：只换行。
- provider 无 `chat_stream`：打印完整响应。

新增 4 个回归测试覆盖两种 provider 的输出行为。

提交：`fix: 修复流式 provider 回答被重复打印的问题`。

## 结果

- 测试从 Slice 3 结束时的约 50 个增长到 81 passed, 2 skipped。
- 新增文件：`src/koda/llm/openai.py`、`src/koda/llm/react.py`、`tests/test_llm_openai.py`、`tests/test_llm_react.py`、`tests/test_cli.py`。
- 修改文件：`src/koda/config.py`、`src/koda/cli.py`、`.env.example`。

## 体会

- 实施计划再详细也可能有 bug，review 时对照已落地的代码能发现文档和实现不一致的地方。
- 子 Agent 开发 + 两阶段 review 虽然迭代多，但能早期发现流式健壮性、参数校验、默认值边界这类问题。
- 运行时 bug（回答两遍）说明“功能通过测试”不等于“用户体验正确”，必须真跑起来。
