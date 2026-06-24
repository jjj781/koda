"""提示词组合器，将 system/task/tool prompt 合并为最终 system message。"""
import json
from dataclasses import dataclass

from koda.llm.types import Message
from koda.prompts.base import PromptTemplate, SystemPrompt, TaskPrompt, ToolPrompt
from koda.prompts.registry import PromptRegistry
from koda.prompts.router import PromptRouter


@dataclass(frozen=True)
class SessionContext:
    """组合 prompt 时需要的会话上下文。"""

    tools: list[dict]
    user_input: str
    explicit_task: str | None = None


class PromptComposer:
    """按优先级和 tag 去重，组合出最终 system message。"""

    SEPARATOR = "\n\n---\n\n"

    def __init__(self, registry: PromptRegistry, router: PromptRouter) -> None:
        self._registry = registry
        self._router = router

    def compose(self, context: SessionContext) -> Message:
        """组合并返回 system message。"""
        task = self._router.route(context.user_input, context.explicit_task)
        system = self._registry.get_system()

        available_tools = [t["name"] for t in context.tools if "name" in t]
        tool_prompts = self._registry.get_tools(available_tools)

        prompts: list[PromptTemplate] = []
        if system:
            prompts.append(system)
        prompts.append(task)
        prompts.extend(tool_prompts)

        prompts = self._deduplicate(prompts)
        prompts.sort(key=lambda p: p.priority, reverse=True)

        variables = {
            "tools": self._format_tools(context.tools),
        }
        rendered = [p.render(variables) for p in prompts]
        content = self.SEPARATOR.join(rendered)
        return Message(role="system", content=content)

    @staticmethod
    def _deduplicate(prompts: list[PromptTemplate]) -> list[PromptTemplate]:
        """按 tag 去重：同 tag 保留 priority 最高者。"""
        best_by_tag: dict[str, PromptTemplate] = {}
        for p in prompts:
            for tag in p.tags:
                existing = best_by_tag.get(tag)
                if existing is None or p.priority > existing.priority:
                    best_by_tag[tag] = p
        # 去重后的集合，保持原有顺序
        seen: set[str] = set()
        result: list[PromptTemplate] = []
        for p in prompts:
            key = p.name
            if key in seen:
                continue
            # 如果该 prompt 的某个 tag 被更高 priority 的替换，则跳过
            if any(best_by_tag[tag] is not p for tag in p.tags if tag in best_by_tag):
                continue
            seen.add(key)
            result.append(p)
        return result

    def list_tasks(self) -> list[str]:
        """返回所有已注册任务 prompt 的名称。"""
        return [t.name for t in self._registry.list_tasks()]

    @staticmethod
    def _format_tools(tools: list[dict]) -> str:
        if not tools:
            return "无可用工具。"
        lines = []
        for t in tools:
            name = t.get("name", "unknown")
            desc = t.get("description", "")
            schema = t.get("input_schema", t.get("parameters", {}))
            lines.append(f"- {name}: {desc}\n  schema: {json.dumps(schema, ensure_ascii=False)}")
        return "\n".join(lines)
