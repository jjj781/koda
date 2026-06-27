"""写文件工具。"""
from pathlib import Path
from typing import Callable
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

    def __init__(self, cwd_provider: Callable[[], Path] | None = None) -> None:
        self._cwd_provider = cwd_provider

    async def execute(self, path: str, content: str) -> str:
        try:
            p = Path(path)
            if not p.is_absolute() and self._cwd_provider is not None:
                p = self._cwd_provider() / p
            p = p.resolve()
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content, encoding="utf-8")
            return "OK"
        except Exception as e:
            return f"写入文件出错: {e}"
