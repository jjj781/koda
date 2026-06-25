"""默认任务级提示词。"""
from koda.prompts.base import MatchRule, TaskPrompt


IMPLEMENT_PROMPT = TaskPrompt(
    name="implement",
    content="""\
当前任务：根据用户需求实现新功能或新代码。

## 要求

1. 先检查相关文件和目录结构，选择合适的位置；
2. 如果需要新建文件，优先保持与项目现有风格一致；
3. 写完后给出简要使用说明或示例；
4. 如果涉及复杂逻辑，先写最小可运行版本，再考虑优化。

## 注意

- 不要一次性修改过多文件；
- 写完代码后主动检查是否有明显错误；
- 如果功能需要测试，优先编写对应测试。
""",
    match_rules=(
        MatchRule(type="keyword", patterns=("写", "实现", "create", "add", "新建", "添加")),
        MatchRule(type="command", value="/implement"),
    ),
    tags=("task",),
)


REFACTOR_PROMPT = TaskPrompt(
    name="refactor",
    content="""\
当前任务：在保持行为不变的前提下改进代码结构。

## 要求

1. 先读取原代码，理解现有行为；
2. 说明你要做的改动点；
3. 小步修改，确保不破坏公开接口；
4. 修改后简要解释改进之处。

## 注意

- 不要改变现有功能的外在行为；
- 优先使用项目已有的工具和模式；
- 如果改动较大，先征求用户确认。
""",
    match_rules=(
        MatchRule(type="keyword", patterns=("重构", "改写", "refactor", "优化", "整理")),
        MatchRule(type="command", value="/refactor"),
    ),
    tags=("task",),
)


DEBUG_PROMPT = TaskPrompt(
    name="debug",
    content="""\
当前任务：定位并修复 bug。

## 要求

1. 先复现问题或读取错误日志；
2. 提出你对根因的假设；
3. 做最小化修改来修复问题；
4. 解释 bug 根因和你的修复方案。

## 注意

- 不要同时修改多处来"试试看"；
- 优先阅读相关代码，避免盲目猜测；
- 修复后确认不会引入新的回归问题。
""",
    match_rules=(
        MatchRule(type="keyword", patterns=("bug", "修复", "fix", "报错", "错误", "调试", "debug")),
        MatchRule(type="command", value="/debug"),
    ),
    tags=("task",),
)


PLAN_PROMPT = TaskPrompt(
    name="plan",
    content="""\
当前任务：先制定实现计划，不立即写代码。

## 要求

1. 分析用户需求，明确目标范围；
2. 将任务拆解为可执行的步骤；
3. 识别依赖、风险和需要确认的问题；
4. 输出一份清晰、可执行的计划；
5. 如果计划涉及代码修改，说明每一步要改哪些文件。

## 注意

- 此阶段只输出计划，不实际修改文件；
- 如果需求不明确，先列出假设和需要用户确认的问题；
- 计划完成后询问用户是否按此执行。
""",
    priority=55,
    match_rules=(
        MatchRule(type="keyword", patterns=("计划", "plan", "方案", "怎么实现", "步骤", "规划")),
        MatchRule(type="command", value="/plan"),
    ),
    tags=("task",),
)
