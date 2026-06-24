# Koda Prompt System Design

## 背景与目标

Koda 当前仅在 `src/koda/llm/react.py` 中为 ReAct 模式硬编码了一段简短的 tool format 提示。Claude/OpenAI provider 完全依赖原生 tool calling，没有注入系统提示，导致模型在身份、行为、输出格式上缺乏一致约束。

本设计目标：

1. 建立一套可维护、可测试、可迭代的提示词体系；
2. 通过系统级 + 任务级 + 工具级提示词提升 Koda 编写/重构/调试代码的能力；
3. 提供显式路由和关键词路由，让提示词能根据用户意图动态选择；
4. 建立自动 eval + 人工 checklist 的验收机制。

## 设计原则

- **代码内模板**：prompt 用 Python dataclass 定义，强类型、可单元测试、可版本化；
- **分层组合**：system + task + tool 三层，按优先级和 tag 去重组合；
- **provider 无感知**：最终只生成一个 `Message(role="system", content=...)`，注入到 `AgentLoop.messages` 最前面；
- **渐进但一次性落地**：本阶段直接完成核心类、默认提示词、CLI/REPL 路由、单元测试和 eval。

## 总体架构

```
┌─────────────────────────────────────┐
│  CLI / REPL                         │
│  --task refactor  /mode refactor    │
└──────────────┬──────────────────────┘
               │ explicit_task
               ▼
┌─────────────────────────────────────┐
│  PromptRouter                       │
│  命令 > 关键词 > fallback           │
└──────────────┬──────────────────────┘
               │ selected task name
               ▼
┌─────────────────────────────────────┐
│  PromptRegistry                     │
│  按 name 返回 System/Task/ToolPrompt│
└──────────────┬──────────────────────┘
               │ prompts
               ▼
┌─────────────────────────────────────┐
│  PromptComposer                     │
│  去重 → 排序 → 拼接                 │
└──────────────┬──────────────────────┘
               │ system message text
               ▼
┌─────────────────────────────────────┐
│  AgentLoop                          │
│  将 system message prepend 到历史   │
└─────────────────────────────────────┘
```

## 核心组件

### PromptTemplate

所有 prompt 的基类。

```python
@dataclass(frozen=True)
class PromptTemplate:
    name: str
    content: str
    variables: tuple[str, ...] = ()
    tags: tuple[str, ...] = ()

    def render(self, variables: dict[str, str]) -> str:
        ...
```

渲染规则：

- 支持 `{{variable}}` 占位符；
- 缺少必需变量时抛出 `PromptRenderError`；
- 多行字符串保留原格式。

### 三层 Prompt

```python
@dataclass(frozen=True)
class SystemPrompt(PromptTemplate):
    priority: int = 100

@dataclass(frozen=True)
class TaskPrompt(PromptTemplate):
    priority: int = 50
    match_rules: tuple[MatchRule, ...] = ()

@dataclass(frozen=True)
class ToolPrompt(PromptTemplate):
    priority: int = 20
    tool_names: tuple[str, ...] = ()
```

组合约束：

- `SystemPrompt` 一次只能有一个生效；多个时取 `priority` 最高；用户显式覆盖机制留到后续扩展；
- `TaskPrompt` 一次只能有一个生效，由 `PromptRouter` 选择；
- `ToolPrompt` 可以同时存在多个，`PromptComposer` 只选择与当前可用工具 `name` 匹配的 prompt。

### MatchRule

```python
@dataclass(frozen=True)
class MatchRule:
    type: Literal["keyword", "command"]
    patterns: tuple[str, ...] = ()      # keyword 用
    value: str = ""                     # command 用
```

### PromptRouter

输入：

- `user_input: str`
- `explicit_task: str | None`
- `registry: PromptRegistry`

逻辑：

1. 若 `explicit_task` 非空且存在对应 task，直接返回该 task；
2. 否则遍历所有 `TaskPrompt.match_rules`：
   - 先匹配 `type="command"` 的规则；
   - 再匹配 `type="keyword"` 的规则；
3. 多个命中时，先按命中规则数量降序，再按 `TaskPrompt.priority` 降序；
4. 无命中时 fallback 到默认 task（默认 `implement`，可在 `PromptRouter` 构造时指定）。

### PromptComposer

组合流程：

1. 获取选中的 system、task、相关 tool prompts；
2. 按 `tag` 去重：相同 tag 只保留 priority 最高者；
3. 按 priority 降序排序；
4. 用 `\n\n---\n\n` 分隔各 prompt 渲染后的内容；
5. 返回 `Message(role="system", content=rendered_text)`。

### PromptRegistry

- 注册：`register(prompt)`；
- 按名称获取：`get_system()`, `get_task(name)`, `get_tools(tool_names)`；
- 支持同名覆盖（用于测试和后续热更新）。

## 默认提示词内容

### SystemPrompt：koda-system

覆盖：

- 身份：Koda 是一个终端 AI 编程助手；
- 行为：先理解需求，再规划步骤，再调用工具；
- 输出格式：
  - 思考过程放在 `<thinking>` 标签内（可选，便于调试）；
  - 代码改动前先说明意图；
  - 最终给用户一个简洁总结；
- 安全约束：不执行危险命令、不确定时询问用户、保留现有代码风格；
- 工具使用：每次尽量只做一个关键动作，观察结果后再继续。

### TaskPrompt：implement

- 目标：根据需求从零实现代码；
- 要求：先检查相关文件、选择合适的文件位置、写完后给出使用说明；
- 关键词：`写`、`实现`、`create`、`add`、`新建`。

### TaskPrompt：refactor

- 目标：在保持行为不变的前提下改进代码结构；
- 要求：先读原代码、说明改动点、小步修改、确保不破坏接口；
- 关键词：`重构`、`改写`、`refactor`、`优化`。

### TaskPrompt：debug

- 目标：定位并修复 bug；
- 要求：先复现/读日志、提出假设、最小化修改、解释根因；
- 关键词：`bug`、`修复`、`fix`、`报错`、`错误`。

### ToolPrompt（示例）

- `execute`：说明危险命令需用户确认，输出只读命令优先；
- `write_file`：写文件前先确认路径，覆盖前检查差异；
- `read_file`：先读最小必要上下文，避免一次性读大文件。

## 与现有代码集成

### AgentLoop

`AgentLoop.__init__` 增加可选参数 `prompt_composer: PromptComposer`，默认使用 `load_default_prompts()` 构造的 composer。

```python
async def run(self, user_input: str, explicit_task: str | None = None) -> str:
    system_msg = self.prompt_composer.compose(
        SessionContext(
            tools=self.tools.get_schemas() if self.tools else [],
            user_input=user_input,
            explicit_task=explicit_task,
        )
    )
    self.messages = self._ensure_system_message(self.messages, system_msg)
    self.messages.append(Message(role="user", content=user_input))
    self._truncate_history()
    # ... 后续循环不变
```

`_ensure_system_message`：若消息列表第一个消息是 system，则替换其内容；否则 prepend。

### CLI / REPL

新增：

- `koda --task refactor "改写这段代码"`
- REPL 内 `/mode refactor` 切换当前会话的默认 task；
- `/help` 列出可用模式。

### Provider 层

Claude/OpenAI/ReAct provider 不需要修改。`ReActProvider` 可继续追加自己的 tool format 说明，作为 system message 之后的补充。

## 文件结构

```
src/koda/prompts/
├── __init__.py
├── base.py              # PromptTemplate, SystemPrompt, TaskPrompt, ToolPrompt, MatchRule
├── registry.py          # PromptRegistry
├── composer.py          # PromptComposer, SessionContext
├── router.py            # PromptRouter
├── loader.py            # 默认 prompt 注册入口
├── defaults/
│   ├── system.py        # koda-system
│   ├── tasks.py         # implement / refactor / debug
│   └── tools.py         # execute / write_file / read_file 等
tests/prompts/
├── test_template.py
├── test_router.py
├── test_composer.py
└── test_registry.py
eval/
├── conftest.py
├── fixtures/
│   ├── implement_add.py
│   ├── refactor_rename.py
│   └── debug_typo.py
└── test_prompt_eval.py
docs/prompts/
└── eval-checklist.md
```

## 测试策略

### 单元测试

| 文件 | 覆盖点 |
|---|---|
| `test_template.py` | 变量替换、缺变量报错、多行保留、tag 读取 |
| `test_router.py` | 命令命中、关键词命中、多命中优先级、fallback |
| `test_composer.py` | system/task/tool 组合、同 tag 去重、priority 排序 |
| `test_registry.py` | 注册、覆盖、按名获取、异常处理 |

### 集成 eval

使用 `ScriptedProvider` 固定模型返回，跑 `AgentLoop.run()`，断言：

- 选中的 task prompt 名称正确；
- 生成的 tool call 名称/参数符合预期；
- 最终响应包含关键模式（如 `def add`、`修复` 等）。

每个 task 至少 2 个 fixture：

- `implement_add.py`：要求写 `add(a, b)`，预期调用 `write_file`；
- `refactor_rename.py`：要求重命名变量，预期先 `read_file` 后 `write_file`；
- `debug_typo.py`：给定报错信息，预期 `read_file` 后 `write_file`。

### 人工 checklist

`docs/prompts/eval-checklist.md` 提供 5 个真实任务，按 1–5 分评估：

- 是否遵循输出格式（先思考、再行动、最后总结）；
- 是否正确选择工具；
- 是否保持现有代码风格；
- 是否解释修改原因；
- 输出是否简洁无废话。

## 验收标准

- [ ] `tests/prompts/` 全部通过；
- [ ] `eval/` 中 6 个 fixture 全部通过；
- [ ] 人工 checklist 平均分 ≥ 4.0；
- [ ] 不破坏现有 `tests/` 中其他测试。

## 后续可扩展（不在本阶段）

- 按项目/语言自定义 system prompt（如 `.koda/prompts.md`）；
- LLM-based intent routing 替代关键词匹配；
- Prompt A/B 测试框架；
- 自动压缩/总结过长的 system prompt。
