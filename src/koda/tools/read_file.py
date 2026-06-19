"""读文件工具。"""
from pathlib import Path
from koda.tools.base import Tool

MAX_FILE_SIZE = 1024 * 1024  # 1MB


class ReadFileTool(Tool):
    name = "read_file"
    description = "读取指定路径的文件内容。"
    parameters = {
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "要读取的文件路径"}
        },
        "required": ["path"],
    }

    async def execute(self, path: str) -> str:
        try:
            p = Path(path)
            if not p.exists():
                return f"读取文件出错: 文件不存在: {path}"
            if p.stat().st_size > MAX_FILE_SIZE:
                return f"读取文件出错: 文件过大（{p.stat().st_size} 字节），请用搜索工具查找特定内容。"
            return p.read_text(encoding="utf-8")
        except Exception as e:
            return f"读取文件出错: {e}"
