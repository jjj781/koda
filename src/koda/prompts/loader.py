"""加载默认提示词并构造 PromptComposer。"""
from koda.prompts.composer import PromptComposer
from koda.prompts.defaults.system import DEFAULT_SYSTEM_PROMPT
from koda.prompts.defaults.tasks import DEBUG_PROMPT, IMPLEMENT_PROMPT, PLAN_PROMPT, REFACTOR_PROMPT
from koda.prompts.defaults.tools import EXECUTE_PROMPT, READ_FILE_PROMPT, WRITE_FILE_PROMPT
from koda.prompts.registry import PromptRegistry
from koda.prompts.router import PromptRouter


def load_default_prompts(default_task: str = "implement") -> PromptComposer:
    """加载默认提示词，返回配置好的 PromptComposer。"""
    registry = PromptRegistry()
    registry.register(DEFAULT_SYSTEM_PROMPT)
    registry.register(IMPLEMENT_PROMPT)
    registry.register(REFACTOR_PROMPT)
    registry.register(DEBUG_PROMPT)
    registry.register(PLAN_PROMPT)
    registry.register(EXECUTE_PROMPT)
    registry.register(WRITE_FILE_PROMPT)
    registry.register(READ_FILE_PROMPT)
    router = PromptRouter(registry, default_task=default_task)
    return PromptComposer(registry, router)
