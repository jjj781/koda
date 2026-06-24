# 每一行都没错，但系统会崩：一次多 Agent 编排的递归陷阱

我 review 完 slice 5 的实施计划，准备让 AI 开工，差点让一个无限递归溜进生产代码。

计划书里每一行都看着没问题：子 Agent 继承主 Agent 的工具系统，共享 ToolRegistry，独立跑一个 AgentLoop。听起来正是设计文档要的"多 Agent 编排"。但当我把计划逐行对照已落地的代码，发现一个组合级隐患——子 Agent 继承的工具里**含 `spawn_agent` 自身**。这意味着子 Agent 能再派生孙 Agent，孙再派生曾孙，直到 LLM 决定"把这个子任务也派出去"的那一刻，token 爆炸或栈深崩溃。

没有任何一行代码是错的。错的是它们组合起来的系统行为。

## 背景：从单 Agent 到多 Agent

Koda2 是我在写的命令行 AI Coding Agent，目标是对标 Claude Code。前四个切片已经搭好了单 Agent 的全部能力：项目骨架、Claude provider、核心四工具（read/write/execute/search）、Rich 流式终端 UI、多 provider 切换。一个 `AgentLoop` 跑 `用户输入 → LLM → tool_calls → 执行 → LLM → ...` 直到 LLM 不再调工具，返回纯文本。

slice 5 要在这个单 Agent 之上加一层编排：让主 Agent 多一个叫 `spawn_agent` 的工具，调用它就能现场造一个子 Agent，给它一个任务，独立跑到完成，把结果作为工具返回值交回主 Agent。子 Agent 自己也能调 read_file、execute 这些工具。

这里有个容易误解的点：子 Agent **不是新进程，也不是新线程**。它是同一个 asyncio event loop 里的另一个 `AgentLoop` 对象，共享主 Agent 的 LLM provider 和工具注册表，但有自己独立的 `self.messages`——上下文是隔离的，工具和模型是共享的。这个"共享 ToolRegistry"的设计，正是递归陷阱的入口。

## 递归是怎么长出来的

计划里 `SpawnAgentTool` 的构造很简单：接收主 Agent 的 provider、tools、renderer，存起来。`execute` 时把这套东西原样传给 `run_sub_agent`，造一个子 AgentLoop 跑任务。

```python
def __init__(self, provider, tools, renderer):
    self._tools = tools          # 主 Agent 的 ToolRegistry

async def execute(self, task):
    return await run_sub_agent(task, self._provider, self._tools, ...)
```

而 `run_sub_agent` 也简单：拿这套 tools 造子 AgentLoop。

```python
async def run_sub_agent(task, provider, tools, renderer):
    sub_loop = AgentLoop(provider=provider, tools=tools, renderer=renderer)
    return await sub_loop.run(task)
```

单看每一行：子 Agent 继承工具系统，是设计文档要的；`spawn_agent` 注册进主 registry，是接入 CLI 要的；子 Agent 拿到这套工具跑任务，再正常不过。但把三行连起来看——主 registry 里有 `spawn_agent`，子 Agent 继承了主 registry，所以子 Agent 的工具集里也有 `spawn_agent`。子 Agent 调它，就造出孙 Agent；孙 Agent 的工具集里还是有 `spawn_agent`。

这不是一个会立刻 crash 的 bug。测试不会暴露它，因为测试用的 `FakeProvider` 直接返回文本，根本不会触发子 Agent 去调 `spawn_agent`。它只在真实 LLM 运行时、且 LLM 碰巧决定"这个子任务可以再派出去"时引爆——而那一天总会来。

修法是在子 Agent 拿到工具之前**过滤掉 `spawn_agent`**。我加了一个 `_make_sub_tools` 函数，默认排除自己：

```python
def _make_sub_tools(parent_tools, allowed):
    sub = ToolRegistry()
    for tool in parent_tools._tools.values():
        if tool.name == "spawn_agent":      # 永远排除自己
            continue
        if allowed is None or tool.name in allowed:
            sub.register(tool)
    return sub
```

注意 `spawn_agent` 的排除写在白名单检查**之前**——哪怕调用者显式把 `spawn_agent` 写进 `allowed` 白名单，也会被剔除。这是双层保险，因为"子 Agent 能不能再派子 Agent"这件事不该由调用方决定，它是系统级的安全约束。

## 并发场景的第二个组合陷阱

递归不是唯一的组合级问题。slice 5 的另一半是并行：`spawn_agent` 接受一个 `tasks` 数组，用 `asyncio.gather` 同时跑多个子 Agent。

计划里所有子 Agent 共享主 Agent 的 `self._renderer`。这听起来也很自然——子 Agent 也该把过程打印给用户看。但真实 provider（比如 `ClaudeProvider`）实现了 `chat_stream`，token 会通过渲染器实时显示。多个子 Agent 并行时，它们的 token 和工具面板同时往同一个 `stdout` 写，屏幕会交错成乱码：

```
⏳ read_file path='a.py'让我看看这个文件
⏳ execute cmd='ls'✓ OK
⏳ read_file内容是...
```

更阴险的是：计划的并行测试用 `FakeProvider`，它没有 `chat_stream`、不产生 tool_calls、不触发渲染。测试跑得欢，全绿，却把真实流式 provider 并行时的交错问题遮得严严实实。和递归一样——单看测试逻辑没问题，组合起来系统行为是错的。

修法是子 Agent 一律以 `renderer=None` 静默运行，结果汇总后由主 Agent 的 `_execute_tool` 统一渲染。`AgentLoop` 里本来就有一行守卫 `if hasattr(provider, 'chat_stream') and self.renderer:`——`renderer=None` 时即使 provider 支持流式也走非流式路径，子 Agent 不会往 stdout 写任何东西。

## 被设计要求、却被 plan 漏掉的能力

除了两个组合级隐患，review 还发现 plan 悄悄漏掉了设计文档明确点名的能力。

设计文档白纸黑字写着 slice 5 要支持"子 Agent 可配置可用工具子集"。但计划的代码里 `SpawnAgentTool.execute(task, tasks)` 根本没有 `allowed_tools` 参数，`run_sub_agent` 也没有。不是写错了，是压根没写。如果埋头按 plan 实施，我会得到一个能跑、能并行、测试全绿的子 Agent 系统，唯独缺了设计文档要的那件事。

更刺眼的是 CLI 接入。设计文档给 slice 5 的验证标准是"主 Agent 分派两个子任务并行完成"。但计划的任务 5.1、5.2 都没有修改 `cli.py` 注册 `SpawnAgentTool` 的步骤——`spawn_agent` 要等到 slice 6 的某个任务才被注册进 CLI。后果是：slice 5 两个任务做完、测试全绿，但 `python -m koda` 里主 Agent 依然没有 `spawn_agent` 工具可用。一个"测试通过"的切片，其实从未被真正可用过。

这违背纵向切片的核心原则——每一步都要有可运行产物。验证标准不能推迟到后面的切片。

把 review 发现的问题整理一下：

| 问题 | 级别 | 根因 |
|---|---|---|
| 子 Agent 递归生成 | 阻塞 | 工具子集未过滤 spawn_agent |
| 并行输出交错 | 阻塞 | 子 Agent 共享主 renderer |
| 工具子集配置缺失 | 重要 | plan 漏掉设计要求的能力 |
| CLI 未接入 spawn_agent | 阻塞 | 验证标准被推迟到 slice 6 |
| 防递归/工具循环测试缺失 | 重要 | 测试用 FakeProvider 不触发真实路径 |

四个阻塞级问题里，没有一个能在"逐行读 plan"时发现。它们都是组合级的——要拿设计目标对照 plan 步骤，要从系统行为层面审视，要把 plan 放到已落地的代码里跑一遍。

## 实施：plan 不是圣旨

修订完 plan，我用 subagent-driven development 实施：每个任务派一个独立子 Agent 写代码和测试，然后依次过 spec review 和 code quality review，不通过就修到通过为止。

这个流程里最让我意外的是 code review 砍掉了两段 plan 里明文写着的代码。

第一处是 `SpawnAgentTool` 的 `renderer` 参数。plan 写的是 `__init__(self, provider, tools, renderer)` 加 `self._renderer = renderer`。但 `execute()` 里硬编码 `renderer=None`（为了静默），`self._renderer` 永远不被读取。这是真死代码，而且会误导读者——字段名叫 `_renderer`，暗示子 Agent 会用主 renderer，和"静默"的设计意图恰好相反。reviewer 让我删掉参数和赋值，cli.py 的调用也跟着改成两参数。

第二处是 `spawn_agent.py` 顶部的 `import asyncio`。5.1 的单任务版本用不到 asyncio（`execute` 用 `await` 直接调 `run_sub_agent`），是 plan 把 5.2 的代码提前抄进了 5.1。删掉，5.2 真正用 `asyncio.gather` 时再加回来。

这两处都不是 bug，功能完全正常。但它们说明一件事：plan 是蓝图，实现要遵循它，但不能盲目照抄未使用的代码。plan 写了不代表该留——代码 review 的价值之一就是把 plan 里"写了但没必要"的东西剔掉。

## 端到端验证那条链

全部任务通过两阶段 review 后，我做了一次最终的整体 review。这一轮最有价值的不是又发现新问题，而是 reviewer 把防递归保证当成一条链追了一遍：

`cli.py` 把 `SpawnAgentTool` 注册进共享 registry → `SpawnAgentTool.__init__` 持有该 registry 的引用 → `execute()` 调 `run_sub_agent(..., self._tools, ...)` → `_make_sub_tools` 过滤 `tool.name == "spawn_agent"`。

链条上任一环节断了，递归就会回来。reviewer 还做了运行时验证：主 registry 含 `spawn_agent`，子 agent 实际拿到的工具集里没有它。无漏洞。

这一轮也揪出一个测试本身的漏洞。防递归测试用 `CaptureSchemasProvider` 捕获传给子 Agent 的工具 schema，但两个并行子 Agent 共享同一个 provider 实例，`self.seen_names = [...]` 每次调用都被覆盖，最终只验证了最后一个子 Agent 的 schema。如果未来出现"只有首次调用才过滤、后续调用不过滤"的 regression，这个测试抓不到。改成累积式断言——把每次调用的 schema 都存进列表，断言长度为 2，再逐个检查都不含 `spawn_agent`。三行改动，把一个"看起来在测、其实没测全"的测试变成真正能守住边界的测试。

## 组合级 bug 长什么样

这次开发给我最深的印象，是组合级 bug 和普通 bug 长得完全不一样。

普通 bug 是某一行写错了——`render_text` 方法不存在、`dict.get` 的默认值不生效、参数类型不匹配。它们在单元测试里就会炸，逐行 review 也能抓到。slice 4 那篇写的全是这类。

组合级 bug 不是任何一行错了，而是若干个各自正确的决定拼在一起时系统行为出错。子 Agent 继承工具系统没错、spawn_agent 注册进 registry 没错、子 Agent 拿工具跑任务没错——拼起来就是无限递归。子 Agent 共享 renderer 没错、并行用 gather 没错、流式 provider 实时输出没错——拼起来就是屏幕交错。这种 bug 单元测试抓不到，因为测试用的 fake 不触发那条真实路径；逐行 review 也抓不到，因为没有一行可指。

抓它们只有两个办法：一是拿设计文档的目标逐条对照 plan 的步骤，看"设计要的能力 plan 有没有漏""plan 写的行为放到已落地的代码里跑得通吗"；二是从系统行为层面审视，问"如果真跑起来、LLM 这么决定、多个子 Agent 同时跑，会发生什么"。

slice 5 的四个阻塞级问题，全部是这么抓出来的。没有一个是逐行读 plan 能发现的。

最后测试定格在 88 passed、2 skipped，新增四个文件，改了一个 cli.py。但数字不是重点。重点是那个无限递归——它从头到尾没让任何测试失败过，如果跳过 review 直接实施，它会安静地躺在代码里，等到某天某个真实用户让 LLM 做一件稍微复杂点的事，然后炸开。

每一行都没错，但系统会崩。这就是组合级 bug。
