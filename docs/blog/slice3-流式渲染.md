# 8 个 commit，3 次推倒重来：给 AI Coding Agent 加上真正的实时渲染

> 记录 Koda2 Slice 3 开发过程——从 Rich 面板到自建增量渲染器。

---

## 背景

Koda2 是一个用 Python 写的命令行 AI Coding Agent。Slice 1 搭了骨架，Slice 2 实现了工具调用循环。Slice 3 的目标是**终端美化**——让输出看起来像 Claude Code。

需求很明确：

1. Markdown 渲染（粗体、代码块、标题）
2. 工具调用可视化（显示工具名、参数、执行状态）
3. **流式输出**——LLM token 实时显示
4. 进度指示器——spinner

每个需求单独看都不难，但组合起来就麻烦了，尤其是第 2 和第 3 点。

---

## 第一版：Rich 面板 + 裸文本流式（26f3f58 → 84bf556）

最直接的做法：用 Rich 的 `Panel` 渲染工具调用，用 `sys.stdout.write` 流式输出文本。

```
工具调用前：
┌─────────────────────────────────┐
│ 🔧 工具调用                      │
│ read_file(path='src/config.py') │
└─────────────────────────────────┘
⏳ read_file 执行中... (spinner)

工具调用后：
┌─────────────────────────────────┐
│ 📋 工具结果                      │
│ """基于 Rich 的终端渲染器...   │
└─────────────────────────────────┘

LLM 响应：
让我读取 config.py 的内容...         ← 裸文本流式，无任何格式
```

问题立即可见：**LLM 回复是裸文本流式，Markdown 源码直接暴露**。

`**粗体**` 不会变粗，`` `代码` `` 没有反色，` ```python ``` ` 没有语法高亮。

---

## 第二版：Rich Live 全文重绘（2257365）

试了 Rich 的 `Live` + `Markdown`：

```python
@contextmanager
def stream_live(self):
    buffer = [""]
    with Live(Markdown(""), console=self.console, refresh_per_second=8) as live:
        def add_token(text: str) -> None:
            buffer[0] += text
            live.update(Markdown(buffer[0]))  # 每 token 重建全文 Markdown 对象
        yield add_token
```

**表面看起来能跑，实际两个致命问题：**

1. **O(n²) 复杂度**。每收到一个 token，`Markdown(buffer)` 重新解析整个文档。500 字的回复、100 个 token，就是 100 次全文解析。

2. **Live 全量刷面板**。`Live` 不是增量更新，是光标上移 → 清除 → 重绘整个区域。长文本时有肉眼可见的闪烁。

这不是"实时渲染"，是"高频全量重绘"。

---

## 第三版：自建增量渲染器（016fdd6）

核心洞察：**Rich 的 `Markdown` 不支持增量解析，你需要自己做。**

思路：

1. 不用 `Live`，不用 `Markdown` 对象
2. 维护一个字符串缓冲区
3. 每收到 token，追加到缓冲区
4. 用正则从缓冲区**开头**扫描已闭合的格式区间
5. 已闭合的 → 立即用 ANSI 转义序列渲染输出
6. 未闭合的 → 保留在缓冲区，等下一个 token

```python
class _IncRenderer:
    def add_token(self, text: str) -> None:
        self._buffer += text
        self._try_flush()    # 尽可能多地输出已闭合格式

    def _match_one(self) -> None:
        # 1) 代码块 ```lang\n...\n```
        m = re.match(r"```(\w*)\n(.*?)\n```", self._buffer, re.DOTALL)
        if m:
            self._console.print(Syntax(code, lang))
            return

        # 2) 粗体 **...**
        m = re.match(r"\*\*(.+?)\*\*", self._buffer)
        if m:
            _write(f"\033[1m{m[1]}\033[22m")
            return

        # 3) 行内代码 `...`
        m = re.match(r"`([^`\n]+)`", self._buffer)
        if m:
            _write(f"\033[7m{m[1]}\033[27m")
            return

        # 4) 安全纯文本：不含 * ` 的字符
        m = re.match(r"[^*`]+", self._buffer)
        if m:
            _write(m[0])
            return

        # 缓冲区以 * 或 ` 开头，不是完整格式 → 留着等闭合
```

效果：

| 格式 | 渲染 |
|------|------|
| `**粗体**` | `\033[1m` ANSI 粗体 |
| `` `代码` `` | `\033[7m` ANSI 反色 |
| ` ```py\ncode\n``` ` | Rich `Syntax` 语法高亮 |
| 未闭合 `**bo` | 缓冲区暂留，不输出 |

**没有全文重解析，没有面板刷新，每个字符到达即处理。**

---

## 小坑：标题被吃了（a1fd866）

测试发现 `## 标题` 没被渲染。

追了下逻辑：纯文本匹配 `[^*`]+` 会吃掉 `#` 字符，因为 `#` 既不是 `*` 也不是 `` ` ``。`# 标` 被当成纯文本输出，等 `题\n` 到达时标题正则已经匹配不上了。

修复：把 `#` 也从纯文本字符集排除。

```diff
- m = re.match(r"[^*`]+", self._buffer)
+ m = re.match(r"[^*`#]+", self._buffer)
```

标题正则只在遇到 `\n` 时闭合——`# 标` + `题\n` 跨 token 不会被误判。

---

## 打磨：精简 + 编码修复（d44c6b6 → b63ffb2）

### 工具调用单行化

之前一个工具调用 3 段面板，8-10 行。改成：

```
⏳ read_file · src/config.py
✓ def load_config(): ...
```

两个辅助函数做参数和结果摘要：

```python
def _summarize_args(args: dict) -> str:
    if len(args) == 1:
        return list(args.values())[0][:80]   # 单参数 → 只显示值
    return ", ".join(f"{k}={v!r}"[:40] for k, v in args.items())[:100]

def _summarize_result(result: str) -> str:
    return result.split("\n")[0][:80]         # 取第一行
```

### Windows 中文乱码

执行 `dir` 命令，输出是 GBK，`decode()` 默认 UTF-8 → `�` 满屏。

统一在 `execute.py` / `read_file.py` / `search.py` 加系统编码检测：

```python
import locale
_SYS_ENCODING = locale.getpreferredencoding(do_setlocale=False) or "utf-8"

def _safe_decode(data: bytes) -> str:
    try:
        return data.decode(_SYS_ENCODING)     # Windows → cp936
    except (UnicodeDecodeError, LookupError):
        return data.decode("utf-8", errors="replace")
```

---

## 最终架构

```
AgentLoop._get_response()
  with renderer.stream_live() as add_token:  ← _IncRenderer 上下文
      provider.chat_stream(on_text=add_token)

_IncRenderer.add_token(text)
  buffer += text
  _try_flush()
    _match_one():
      1) ```lang\n...\n```   → Rich Syntax 语法高亮
      2) #{1,6} text\n      → ANSI bold
      3) **text**            → ANSI bold
      4) `text`              → ANSI reverse
      5) [^*`#]+             → sys.stdout.write
      └ 未闭合 → 保留缓冲区

AgentLoop._execute_tool(tc)
  renderer.render_tool_call(name, args)   → ⏳ name · args
  tool.execute(**args)
  renderer.render_tool_result(result, e)  → ✓/✗ summary
```

---

## 统计

| 指标 | 数值 |
|------|------|
| 历时 | 2 天（6/19 23:53 → 6/20 20:18） |
| Commits | 8 |
| 新建文件 | 4（renderer + 测试） |
| 修改文件 | 7 |
| 新增代码 | 1243 行 |
| 删除代码 | 106 行 |
| 推倒重来 | 3 次（面板 → Live → 自建增量） |
| 最终测试 | 48 passed, 1 skipped |

---

## 经验

1. **Rich `Markdown` 不适合流式场景。** 它是为静态文档设计的，每次调用都重新解析全文。流式场景需要增量方案。

2. **`Live` 不是 `print` 的替代品。** `Live` 是面板级的全量刷新，不是字符级的追加。它适合计数器、进度条，不适合流式 Markdown。

3. **ANSI 转义序列值得自己写。** 三行代码（`\033[1m` / `\033[7m` / `\033[2Xm`）就覆盖了 90% 的 LLM 输出格式需求，不需要依赖任何渲染库。

4. **`locale.getpreferredencoding()` 是跨平台的正确选择。** 不要硬编码 `utf-8`，Windows 中文环境是 cp936，Linux 是 utf-8。

5. **先跑通再优化。** 第一版虽然是裸文本，但它验证了整个 Agent Loop + 流式回调的架构是对的。后面两次升级只改 renderer.py 内部实现，不改接口。
