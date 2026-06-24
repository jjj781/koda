# 文档会撒谎，代码不会：一次多 Provider 切换的开发实录

我原本信心满满：给 Koda2 增加多 LLM provider 支持，不过是加一个 OpenAI adapter、套一个 ReAct fallback、再改一下 CLI。计划书已经写得很清楚，前三个切片也跑得顺顺当当。直到 review 阶段，AI 指着文档说：「这里调用了 `renderer.render_text()`，但 `RichRenderer` 根本没有这个方法。」我后背一凉。

这不是唯一一处。从 50 个测试到 81 个测试，Slice 4 用一整天告诉我：文档会撒谎，代码不会。最惊险的不是 OpenAI 适配器，而是 `config.get("model", default)` 那个看起来人畜无害的默认值。

Koda2 是我用 Python 写的命令行 AI Coding Agent，目标是对标 Claude Code：多 LLM provider、核心工具调用、Rich 终端 UI、多 Agent 编排。前三个切片已经搭好骨架、工具循环和流式界面，Slice 4 的任务是支持 Claude、OpenAI 和本地模型三种 provider 切换。听起来很边界清晰，对不对？

但在动手写代码之前，我先把设计文档和实施计划交给 AI 做了一次 review。结果它把计划书按在已落地的代码上逐条核对，发现了五个按文档执行就会立刻失败的 bug：

- `renderer.render_text(response)` 被调用了，但 `RichRenderer` 只有 `print_markdown` 和 `stream_live`。
- OpenAI 测试用例把普通 dict 塞进 `tool_results`，而实现期望的是 `ToolResult` 对象。
- `local` provider 同时被要求必须设置 `OPENAI_API_KEY`，又被默认成 `"not-needed"`。
- `config.py` 更新时删掉了已有的 `anthropic_base_url`，导致 Claude 的自定义 endpoint 和模型名丢失。
- ReAct system prompt 只给工具名和描述，没有参数 schema，本地模型很容易猜错参数格式。

这些 bug 不在代码里，而在计划里。如果只是埋头按文档写，第一行 import 都不会报错，但跑起来的瞬间就会以各种姿势 crash。

修完文档后，我用了一个比较重的流程来实施：每个任务派一个独立的子 Agent 写代码和测试，然后依次过 spec review 和 code quality review。任何 review 不通过，就修到通过为止。这个流程迭代很多，但把问题拦在了提交之前。

三个任务的review结果可以概括成下面这张表：

| 任务 | 初版问题 | 修复后仍被抓住的问题 |
|---|---|---|
| OpenAI adapter | 测试覆盖浅 | `chat_stream()` 没处理 `chunk.choices` 为空；`tc.function` 可能为 `None` |
| ReAct adapter | 没有 `chat()` 异步测试 | `tools` 为空时仍注入 prompt；`name` 缺失抛 `KeyError`；`args` 非字典 |
| CLI 切换 | Claude 默认模型实际会传空字符串 | `local` 默认 base_url 会误连 OpenAI 官方 API |

注意，第三行的「默认模型传空字符串」就是开头说的那个惊险默认值。`load_config()` 把 `model` 默认设成 `""`，而代码里写的是 `config.get("model", "claude-3-5-sonnet-20241022")`。`dict.get` 的默认值只在 key 不存在时生效，key 存在但值为空字符串时，它会把空字符串原样传给 ClaudeProvider，覆盖构造器里的默认值。这个 bug 单元测试不会立刻暴露——除非你显式断言模型名——但真跑起来，API 请求里的 `model` 就是空的。

等全部测试都绿了，我以为 Slice 4 已经稳了。结果用户一跑起来就说：「每个问题都会回答两遍。」

原因是流式输出。Claude 和 OpenAI provider 实现了 `chat_stream()`，token 通过 `RichRenderer.stream_live()` 实时显示在终端上。但 `cli.py` 在 `loop.run()` 返回之后，又 `print(f"\n{response}")` 把最终内容打印了一遍。测试里测的是「函数返回正确」，没测「终端上会不会把同一段文字打两次」。功能对了，体验错了。

修复方案很小：把输出逻辑抽成 `_print_response(provider, response)`。如果 provider 有 `chat_stream`，说明已经流式输出过，只换行；如果没有，才是非流式 provider，需要打印完整响应。同时为两种行为各补了回归测试。

```python
def _print_response(provider, response: str | None) -> None:
    if hasattr(provider, "chat_stream"):
        print()
    elif response:
        print(f"\n{response}")
    else:
        print()
```

最后晒一下结果：测试从 Slice 3 结束时的约 50 个，增长到 81 个；新增 `openai.py`、`react.py` 两个 provider 和对应的测试文件，还有一份 `test_cli.py`；`.env.example` 也补全了多 provider 配置。

但数字不是重点。这次开发给我留下的三条教训更重要：

1. **文档也要被 review。** 计划书不是圣旨，把它和已落地代码逐条对一遍，能发现很多「看起来对、跑起来错」的问题。
2. **默认值是 bug 高发区。** `dict.get(key, default)` 在 key 存在但值为空字符串时不会回退；如果要语义上的「未设置则回退」，用 `or` 或显式判断。
3. **测试通过不等于体验正确。** 单元测试验证函数返回值，但「终端上会不会重复打印」「流式 token 有没有被吃掉」这类体验问题，必须真跑起来才能发现。

下次再有人说「这个功能很简单，按计划写就行」，我大概会先问他：你确定计划本身没问题吗？




