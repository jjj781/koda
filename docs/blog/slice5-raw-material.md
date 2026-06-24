# Slice 5 实施过程原始素材

## 起点

用户用 Python 写的命令行 AI Coding Agent（Koda2）已完成前四个切片：
- Slice 1: 项目骨架 + Claude provider + 文本 REPL
- Slice 2: Tool 抽象 + 核心四工具 + Agent 循环
- Slice 3: Rich 终端 UI + 流式输出
- Slice 4: 多 LLM provider 支持（Claude / OpenAI / local）

接下来做 Slice 5：子 Agent 编排——主 Agent 能派生子 Agent 并行工作。

## 第一步：Review 设计与计划，发现 slice 5 的设计脱节

用户让 review `2026-06-17-koda2-design.md` 和 `2026-06-17-koda2-implementation.md` 的 slice 5 部分，检查任务拆分和设计是否合理。

对照前四个 slice 已落地的真实代码（loop.py / base.py / cli.py / renderer.py）逐条核对，发现 plan 的 slice 5 有几处设计目标与实现脱节：

### 阻塞级问题

1. **CLI 未接入 spawn_agent，验证标准无法达成**
   - 设计文档给 slice 5 的验证标准是"主 Agent 分派两个子任务并行完成"。
   - 但 plan 的任务 5.1/5.2 都没有修改 cli.py 注册 SpawnAgentTool 的步骤。当前 cli.py 只注册 read/write/execute/search 四个工具。
   - SpawnAgentTool 要等到 slice 6 任务 6.4 的 create_tools() 才被注册。
   - 后果：slice 5 两个任务做完、测试全绿，但 `python -m koda` 里主 Agent 依然没有 spawn_agent 工具可用。违背纵向切片"每步都有可运行产物"原则——验证被推到 slice 6.4。

2. **子 Agent 递归生成 + 并行 renderer 输出交错**
   - 设计文档要求子 Agent "可配置可用工具子集"、"共享 ToolRegistry 的独立 AgentLoop 实例"。
   - 但 plan 实现里 SpawnAgentTool 直接把主 Agent 的 self._tools（含 spawn_agent 自身）传给子 Agent，没有子集过滤。
   - 隐患 A：无限递归——子 Agent 能再调 spawn_agent 生成孙 Agent，无深度限制，LLM 一旦决定"把子任务也派出去"就递归到 token 爆炸或栈深。
   - 隐患 B：并行输出交错——5.2 用 asyncio.gather 并行跑多个子 Agent，但共享主 Agent 的 self._renderer。真实 provider（ClaudeProvider 有 chat_stream）会触发流式分支，多个子 Agent 同时往同一个 stdout/console 写 token 和工具面板，屏幕交错混乱。5.2 的并行测试用 FakeProvider（无 renderer、无 tool_calls）测，能过，但掩盖了这个问题。

### 重要问题

3. 设计要求的"工具子集配置"完全未实现——设计文档明确列为 slice 5 能力，但 plan 里 SpawnAgentTool.execute(task, tasks) 没有 allowed_tools 参数，run_sub_agent 也没有。属被设计要求却被实现漏掉的功能。

4. 测试覆盖不到位：5.1 的 test_run_sub_agent 用 FakeProvider 直接返回文本，没测子 Agent 真的执行工具调用链（tool_calls → execute → 再 chat 的循环）。没有测试验证"子 Agent 不应拥有 spawn_agent"（防递归）。没有并行 + renderer 的交错测试。

5. slice 5 缺端到端手动烟雾测试（slice 2/3 都有）。

### 轻微问题

6. SpawnAgentTool.__init__ 调 super().__init__() 风格不一致（其他工具没有 __init__）。
7. required: [] 对 LLM 不够友好（task 和 tasks 都可选，没表达"至少传一个"）。

### 任务拆分本身的评价

5.1（生成工具 + 单任务）/ 5.2（并行）拆分本身合理——先跑通单子 Agent，再加 asyncio.gather 并行，增量小、可独立验证。问题不在拆分，而在每个任务的内容缺失了接入和隔离。

## 第二步：修订 plan

用户让直接修订 plan 文档。

修订内容：
- 5.1 增加：_make_sub_tools 工具子集过滤（默认排除 spawn_agent 防递归 + allowed_tools 白名单）；子 Agent 以 renderer=None 静默运行；修改 cli.py 注册 SpawnAgentTool 步骤；子 Agent 走工具循环的测试；手动烟雾测试。
- 5.2 增加：并行时子 Agent 用独立/静默 renderer；并行交错测试；端到端"分派两个子任务并行完成"的验证。
- 同步：测试覆盖汇总表（sub_agent 1→3、spawn_agent 2→4，合计 65→69）；切片 6.4 create_tools() 注释；依赖关系图。

提交：`docs: 修订 slice 5 子 Agent 计划，补工具子集隔离与 CLI 接入`。

## 第三步：实施（subagent-driven-development）

用户授权直接在 master 实施（skill 本要求隔离工作区，用户明确选了直接在 master）。

每个任务派独立子 Agent 实现，然后依次过 spec review 和 code quality review，不通过就修到通过为止。全部完成后做最终整体 review。

### 任务 5.1：子 Agent 生成工具（含工具子集隔离 + CLI 接入）

实现 4 个文件：
- `src/koda/agent/sub_agent.py`：_make_sub_tools（过滤工具子集，默认排除 spawn_agent）+ run_sub_agent（独立 AgentLoop 运行）。
- `src/koda/tools/spawn_agent.py`：SpawnAgentTool，execute 内部延迟导入 run_sub_agent，子 Agent 永以 renderer=None 静默执行。
- `src/koda/cli.py`：import 追加 SpawnAgentTool；main() 内将 tools 注册块移至 create_provider 之后，注册 SpawnAgentTool。
- `tests/test_sub_agent.py`：3 个测试。

Implementer 报告 DONE，3 测试通过，全套件 84 passed/2 skipped 无回归。提交 9bcf286。

**Spec review：✅ 合规。** 逐项核验通过。发现一处 cosmetic：spawn_agent.py 顶部 import asyncio 未使用。

**Code quality review：Needs changes。** 两项 Minor：
1. 移除 spawn_agent.py:6 未使用的 import asyncio（5.2 再加回）。
2. 移除 SpawnAgentTool.__init__ 的 renderer 参数 + self._renderer 死代码（execute 硬编码 renderer=None，永不读取 self._renderer）。这是真死代码，且与"静默"设计相悖，留着误导读者。

修复：新提交 6f02d70。保留 2-arg __init__，cli.py 调用改为 SpawnAgentTool(provider=provider, tools=tools)。

Code quality 复评：✅ Approved。

### 任务 5.2：并行子 Agent 执行（含 renderer 隔离）

实现 2 个文件：
- `src/koda/tools/spawn_agent.py`：扩展 execute 支持 tasks 数组并行（asyncio.gather + return_exceptions=True），renderer 始终 None。
- `tests/test_spawn_agent.py`：4 个测试。

⚠️ 关键细节：plan 的 5.2 代码块仍带 renderer 参数，但实际文件已被 5.1 的 code review 清理成 2-arg。implementer 按 5.2 plan 整段替换但保留 2-arg __init__。

implementer 还发现：plan 测试代码里 `SpawnAgentTool(P, Reg, None)` 传了第三个 None 参数，但 __init__ 是 2-arg 会 TypeError。所以把测试全部适配成 `SpawnAgentTool(P, Reg)`（去掉 , None）。

另一处偏差：测试的 FakeRegistry 加了 __init__ + self._tools = {}，因为 sub_agent._make_sub_tools 直接访问 parent_tools._tools（私有属性，5.1 plan 原代码就有）。这是测试 fake 的最小适配，未碰生产代码。

Implementer 报告 DONE，4 测试通过，全套件 88 passed/2 skipped 无回归。提交 09075e6。

**Spec review：✅ 合规。** 重点核实：2-arg 构造函数保留、防递归测试用真实 ToolRegistry、cli.py 未动、4 测试通过。

**Code quality review：Approved。** 三项 Minor 均非阻塞：
- test (b) 只断言任务 A/B 内容，不断言 C。
- test (c) CaptureSchemasProvider.seen_names 被两个并行子 Agent 覆盖，只验证到最后一个子 Agent 的 schema。
- 单任务（len==1）返回裸结果无 [子 Agent 1] 前缀 vs 并行有前缀——有意设计。

### 最终整体 review

reviewer 给出 Ready to merge，无 Critical/Important，4 个 Minor。建议现在修两项：
- M1：sub_agent.py docstring 引用不存在的 SilentRenderer（实际用 renderer=None），误导性文档。
- M4：test (c) seen_names 被覆盖，改为累积式断言（seen_names_per_call），可捕获"仅首次过滤"的 regression。

修复：新提交 40327c9。docstring 改为"建议传 None（静默）"；CaptureSchemasProvider 改用 seen_names_per_call 累积每次调用 schema，断言 len==2 + 逐次循环断言 spawn_agent not in / read_file in。

M2（单任务 vs 并行错误呈现不一致）、M3（三元嵌套表达式密度高）留作 follow-up。

## 最终代码结构

### sub_agent.py（新，39 行）

```python
def _make_sub_tools(parent_tools, allowed):
    sub = ToolRegistry()
    for tool in parent_tools._tools.values():
        if tool.name == "spawn_agent":      # 永远排除自己
            continue
        if allowed is None or tool.name in allowed:
            sub.register(tool)
    return sub

async def run_sub_agent(task, provider, tools, renderer, allowed_tools=None):
    sub_tools = _make_sub_tools(tools, allowed_tools)
    sub_loop = AgentLoop(provider=provider, tools=sub_tools, renderer=renderer)
    return await sub_loop.run(task)
```

### spawn_agent.py（新，62 行）

- __init__(self, provider, tools)：2-arg，无 renderer（code review 砍掉的死代码）。
- execute(task="", tasks=None)：三路径——单任务直跑 run_sub_agent；多任务 asyncio.gather(return_exceptions=True) 并行；空输入返回错误字符串。
- 并行结果格式：[子 Agent N] ... 或 [子 Agent N 错误] ...，用 \n\n 连接。
- 所有 run_sub_agent 调用 renderer=None, allowed_tools=None。
- 延迟导入 run_sub_agent 避免循环导入。

### cli.py（改）

- import 加 SpawnAgentTool。
- main() 顺序：provider → tools → loop（原来是 tools → provider → loop）。SpawnAgentTool 需要 provider 才能造，所以调整顺序。
- 注册 SpawnAgentTool(provider=provider, tools=tools)。
- create_provider / _print_response / REPL 循环全部未动。

## 核心设计点（可用于博客的技术深度）

1. **子 Agent 不是新进程/新线程**，是同一 asyncio event loop 里的另一个 AgentLoop 对象，共享 provider 和 ToolRegistry，但独立 self.messages（上下文隔离）。

2. **防递归是第一安全机制**。spawn_agent 被注册进主 registry，如果不过滤，子 Agent 能再调 spawn_agent 生孙 Agent，无限递归。_make_sub_tools 在白名单检查之前先排除 spawn_agent，是双层保险。

3. **静默渲染避免并行输出交错**。并行时多个子 Agent 共享同一个 stdout，如果都流式打印 token 和工具面板，屏幕交错成乱码。子 Agent 一律 renderer=None，结果汇总后由主 Agent 的 _execute_tool 统一渲染。loop.py:30 的 `and self.renderer` 守卫确保 renderer=None 时即使 provider 有 chat_stream 也走非流式 chat 路径。

4. **asyncio.gather(return_exceptions=True)**：某个子 Agent 崩了不会拖垮其他子 Agent，异常被作为返回值收集，格式化成 [子 Agent N 错误]。不用 return_exceptions=True 则一个崩全部崩。

5. **plan 是蓝图但不能盲目照抄未使用代码**。code review 砍掉的两个东西：
   - SpawnAgentTool 的 renderer 参数：plan 写了但永不被读 → 删。
   - spawn_agent.py 顶部 import asyncio（5.1 阶段）：5.1 单任务版用不到，是 plan 照抄进来的未使用导入 → 5.1 删，5.2 加回（5.2 真用 asyncio.gather）。

6. **反递归保证端到端验证**：最终 review 追踪了完整链条——cli.py:85 把 SpawnAgentTool 注册到共享 registry → SpawnAgentTool.__init__ 持有该 registry 引用 → execute() 调 run_sub_agent(..., self._tools, ...) → _make_sub_tools 过滤 tool.name == "spawn_agent"。运行时验证：主 registry 含 spawn_agent，子 agent 仅看到其他工具。无漏洞。

## 结果

- 4 个提交：9bcf286（feat 5.1）、6f02d70（refactor 清理）、09075e6（feat 5.2）、40327c9（refactor 最终清理）。
- 测试：88 passed, 2 skipped（2 个 skipped 是既有需真实 API key 的测试），无回归。slice 5 新文件 ruff 0 错误。
- 新增文件：sub_agent.py、spawn_agent.py、test_sub_agent.py、test_spawn_agent.py。修改：cli.py。

## 未做（需手动）

两处需真实 ANTHROPIC_API_KEY 的端到端烟雾测试，subagent 无法执行：
- 5.1 步骤 6：让主 Agent 用 spawn_agent(task=...) 读取文件并总结。
- 5.2 步骤 4：让主 Agent 用 spawn_agent(tasks=[...]) 并行分派两个子任务，验证终端无交错、结果汇总为 [子 Agent 1]...[子 Agent 2]...。

## 可提炼的教训（对比 slice 4 博客的三条教训结构）

- 纵向切片的"可运行产物"原则：验证标准不能推迟到后面的切片。slice 5 原计划把 CLI 接入推到 slice 6.4，导致本切片测试全绿但功能不可用。
- 设计文档明确要求的能力（工具子集配置）可能在 plan 实现里被悄悄漏掉——review 时要拿设计文档的目标逐条对照 plan 的步骤。
- 并发场景下"测试通过"尤其会骗人：FakeProvider 无 renderer 无 tool_calls，并行测试全绿，但真实流式 provider 并行时输出交错的体验问题被完全掩盖。
- 子 Agent 递归是隐性炸弹：plan 给的代码把主 tools 原样传给子 Agent，单看每行都没错，但组合起来就是无限递归。需要从"系统行为"层面审视，不是逐行。
- code review 能砍掉 plan 里的死代码（renderer 参数、未使用 import）——plan 不是圣旨，实现要遵循但不能盲目照抄。
