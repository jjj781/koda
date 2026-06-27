"""读文件工具。"""
import locale
from pathlib import Path
from typing import Callable
from koda.tools.base import Tool

MAX_FILE_SIZE = 1024 * 1024  # 1MB
_SYS_ENCODING = locale.getpreferredencoding(do_setlocale=False) or "utf-8"


def _read_text(path: Path) -> str:
    """尝试系统编码读取，失败回退 UTF-8。"""
    try:
        return path.read_text(encoding=_SYS_ENCODING)
    except (UnicodeDecodeError, LookupError):
        return path.read_text(encoding="utf-8", errors="replace")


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

    def __init__(self, cwd_provider: Callable[[], Path] | None = None) -> None:
        self._cwd_provider = cwd_provider

    async def execute(self, path: str) -> str:
        try:
            p = Path(path)
            if not p.is_absolute() and self._cwd_provider is not None:
                p = self._cwd_provider() / p
            p = p.resolve()
            if not p.exists():
                return f"读取文件出错: 文件不存在: {path}"
            if p.stat().st_size > MAX_FILE_SIZE:
                return f"读取文件出错: 文件过大（{p.stat().st_size} 字节），请用搜索工具查找特定内容。"
            return _read_text(p)
        except Exception as e:
            return f"读取文件出错: {e}"
