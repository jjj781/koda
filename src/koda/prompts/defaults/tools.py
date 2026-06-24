"""默认工具级提示词。"""
from koda.prompts.base import ToolPrompt


EXECUTE_PROMPT = ToolPrompt(
    name="tool-execute",
    tool_names=("execute",),
    content="""\
## execute 工具使用说明

- 优先使用只读命令（如 ls、cat、grep）了解情况；
- 写操作或可能影响系统的命令前，先说明你要做什么；
- 危险命令（如 rm -rf）需要用户确认，不要绕过权限检查；
- 命令超时为 60 秒，避免运行长时间阻塞的命令。
""",
    tags=("tool",),
)


WRITE_FILE_PROMPT = ToolPrompt(
    name="tool-write_file",
    tool_names=("write_file",),
    content="""\
## write_file 工具使用说明

- 写文件前先确认目标路径是否正确；
- 覆盖已有文件前，先读取原文件内容并说明差异；
- 尽量一次性写入完整内容，避免多次追加造成文件不完整；
- 保持与项目现有代码风格一致。
""",
    tags=("tool",),
)


READ_FILE_PROMPT = ToolPrompt(
    name="tool-read_file",
    tool_names=("read_file",),
    content="""\
## read_file 工具使用说明

- 先读最小必要的上下文，避免一次性读取大文件；
- 如果需要理解整体结构，可以先读文件开头和关键函数；
- 读取后根据内容决定下一步动作。
""",
    tags=("tool",),
)
