"""写文件工具。"""
from pathlib import Path
from koda.tools.base import Tool


class WriteFileTool(Tool):
    name = "write_file"
    description = "将内容写入文件，创建或覆盖文件。"
    parameters = {
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "要写入的文件路径"},
            "content": {"type": "string", "description": "要写入的内容"},
        },
        "required": ["path", "content"],
    }

    async def execute(self, path: str, content: str) -> str:
        try:
            Path(path).parent.mkdir(parents=True, exist_ok=True)
            Path(path).write_text(content, encoding="utf-8")
            return "OK"
        except Exception as e:
            return f"写入文件出错: {e}"
