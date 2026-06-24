"""任务提示词路由。"""
from koda.prompts.base import MatchRule, TaskPrompt
from koda.prompts.registry import PromptRegistry


class PromptRouter:
    """根据用户输入和显式命令选择任务级 prompt。"""

    def __init__(self, registry: PromptRegistry, default_task: str = "implement") -> None:
        self._registry = registry
        self._default_task = default_task

    def route(self, user_input: str, explicit_task: str | None = None) -> TaskPrompt:
        """选择匹配的 TaskPrompt；无命中时返回默认任务。"""
        if explicit_task:
            task = self._registry.get_task(explicit_task)
            if task:
                return task

        tasks = self._registry.list_tasks()
        candidates: list[tuple[TaskPrompt, int]] = []
        for task in tasks:
            score = self._score_task(task, user_input)
            if score > 0:
                candidates.append((task, score))

        if candidates:
            # 命中规则数越多越优先；相同则 priority 越高越优先
            candidates.sort(key=lambda item: (item[1], item[0].priority), reverse=True)
            return candidates[0][0]

        default = self._registry.get_task(self._default_task)
        if default is None and tasks:
            default = tasks[0]
        if default is None:
            raise RuntimeError("No task prompts registered")
        return default

    def _score_task(self, task: TaskPrompt, user_input: str) -> int:
        score = 0
        for rule in task.match_rules:
            if self._rule_matches(rule, user_input):
                score += 1
        return score

    @staticmethod
    def _rule_matches(rule: MatchRule, user_input: str) -> bool:
        text = user_input.strip().lower()
        if rule.type == "command":
            return text.startswith(rule.value.lower())
        if rule.type == "keyword":
            return any(p.lower() in text for p in rule.patterns if p)
        return False
