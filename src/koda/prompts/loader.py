"""加载默认提示词并构造 PromptComposer。"""
from koda.prompts.base import SystemPrompt
from koda.prompts.composer import PromptComposer
from koda.prompts.defaults.system import DEFAULT_SYSTEM_PROMPT
from koda.prompts.defaults.tasks import IMPLEMENT_PROMPT, PLAN_PROMPT
from koda.prompts.defaults.tools import EXECUTE_PROMPT, READ_FILE_PROMPT, WRITE_FILE_PROMPT
from koda.prompts.registry import PromptRegistry
from koda.prompts.router import PromptRouter


def load_default_prompts(
    default_task: str = "implement",
    skill_index_text: str = "",
    agent_index_text: str = "",
    system_prefix: str = "",
) -> PromptComposer:
    """加载默认提示词，返回配置好的 PromptComposer。

    skill_index_text 非空时，拼进 system prompt content 末尾。
    agent_index_text 非空时，拼在 skill 段之后。
    system_prefix 非空时，拼在 system content 最前（角色系统提示词前缀）。
    """
    system_content = DEFAULT_SYSTEM_PROMPT.content
    if skill_index_text:
        system_content = system_content + "\n\n" + skill_index_text
    if agent_index_text:
        system_content = system_content + "\n\n" + agent_index_text
    if system_prefix:
        system_content = system_prefix + "\n\n" + system_content

    if system_content != DEFAULT_SYSTEM_PROMPT.content:
        system = SystemPrompt(
            name=DEFAULT_SYSTEM_PROMPT.name,
            content=system_content,
            variables=DEFAULT_SYSTEM_PROMPT.variables,
            tags=DEFAULT_SYSTEM_PROMPT.tags,
            priority=DEFAULT_SYSTEM_PROMPT.priority,
        )
    else:
        system = DEFAULT_SYSTEM_PROMPT

    registry = PromptRegistry()
    registry.register(system)
    registry.register(IMPLEMENT_PROMPT)
    registry.register(PLAN_PROMPT)
    registry.register(EXECUTE_PROMPT)
    registry.register(WRITE_FILE_PROMPT)
    registry.register(READ_FILE_PROMPT)
    router = PromptRouter(registry, default_task=default_task)
    return PromptComposer(registry, router)
