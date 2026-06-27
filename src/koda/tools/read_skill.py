"""read_skill 内置只读工具：按 name 拉取 SKILL.md 正文。"""
from koda.tools.base import Tool


class ReadSkillTool(Tool):
    name = "read_skill"
    description = "读取指定 skill 的完整指令内容。"
    parameters = {
        "type": "object",
        "properties": {
            "name": {
                "type": "string",
                "description": "要读取的 skill 名称",
            }
        },
        "required": ["name"],
    }

    def __init__(self, registry) -> None:
        """registry: koda.skills.registry.SkillRegistry 实例。"""
        self._registry = registry

    async def execute(self, name: str) -> str:
        path = self._registry.get_path(name)
        if path is None:
            return f"错误：未找到 skill '{name}'。"
        try:
            return path.read_text(encoding="utf-8")
        except OSError as e:
            return f"错误：读取 skill '{name}' 失败: {e}"
